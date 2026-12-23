// 직렬 공정의 모델베이스: cevsim 고유 모델. models.py 의 모델과 행위가 같다.
// 일감의 도착 시각과 작업량은 fid_load 로 준 표에서 읽는다. 시각은 정수 눈금이다.
// 엔진은 모델에 지금 시각을 주지 않는다. 그래서 메시지에 낸 시각을 싣고, 내부 전이의 시각은 잡아 둔 due 로 안다.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "atomic_model.hpp"
#include "ses_cevsim.hpp"
#include "value_message.hpp"

using namespace evsim;

namespace {

typedef std::int64_t Tick;
const Tick NEVER = -1;

struct Job { std::int32_t id; std::int32_t to; Tick at; };
struct Ack { std::int32_t server; std::int32_t pad; Tick at; };

std::vector<Tick> arrivals, sizes, left_at;      // sizes 는 (일감, 단)의 행 우선이다
std::int64_t events = 0, ignored = 0;            // ignored: 서버가 제 것이 아니라서 버린 입력
std::int32_t next_server = 0;

class CTimed : public CAtomicModel               // 다음 사건의 절대 시각 due 로 일정을 잡는 바탕
{
public:
    CTimed(const std::string& name) : CAtomicModel(name), run("RUN", Infinity), now(0), due(NEVER) { set_current_state(&run); }
    Time time_advance() override { return due == NEVER ? Infinity : (Time)std::max<Tick>(0, due - now); }
    void external_transition(Port&, Message&) override { events++; }
    void internal_transition() override { events++; now = due; fire(); }
    virtual void fire() = 0;
    State run;
    Tick now, due;
};

class CSource : public CTimed
{
public:
    CSource(const std::string& name) : CTimed(name), k(0) { register_output_port(out); plan(); }
    void plan() { due = k < (std::int32_t)arrivals.size() ? arrivals[k] : NEVER; }
    void output_function(MessageDeliverer& d) override { d.insert_value(this, out, Job{k, -1, due}); }
    void fire() override { k++; plan(); }
    std::int32_t k;
    ValuePort<Job> out{"out"};
};

class CSink : public CTimed
{
public:
    CSink(const std::string& name) : CTimed(name) { register_input_port(in); }
    void external_value_transition(Port&, const ValueMessage& m) override
    {
        events++;
        const Job job = m.as<Job>().value();
        left_at[job.id] = job.at;
    }
    void output_function(MessageDeliverer&) override {}
    void fire() override {}
    ValuePort<Job> in{"in"};
};

class CBuffer : public CTimed
{
public:
    CBuffer(const std::string& name) : CTimed(name)
    {
        register_input_port(in);
        register_input_port(ack);
        register_output_port(out);
    }
    void plan() { due = !queue.empty() && !free.empty() ? now : NEVER; }
    void external_value_transition(Port& port, const ValueMessage& m) override
    {
        events++;
        if (port == in) {
            const Job job = m.as<Job>().value();
            now = job.at;
            queue.push_back(job.id);
        } else {
            const Ack a = m.as<Ack>().value();
            now = a.at;
            free.push_back(a.server);
        }
        plan();
    }
    void output_function(MessageDeliverer& d) override { d.insert_value(this, out, Job{queue.front(), free.front(), due}); }
    void fire() override { queue.pop_front(); free.pop_front(); plan(); }
    std::deque<std::int32_t> queue, free;
    ValuePort<Job> in{"in"}, out{"out"};
    ValuePort<Ack> ack{"ack"};
};

// 일감을 받을 서버에만 보내는 버퍼. 서버마다 출력 포트가 하나다. 비용의 조건을 잴 때만 쓴다.
// 서버의 번호는 단 안에서 잇달아 있고, 처음의 알림에서 가장 작은 번호를 안다. 어긋나면 ignored 가 0이 아니다.
class CDirected : public CBuffer
{
public:
    CDirected(const std::string& name, int n) : CBuffer(name), first(-1)
    {
        for (int i = 0; i < n; i++) {
            const std::string k = std::to_string(i);
            outs.push_back(std::make_unique<ValuePort<Job>>("out" + std::string(k.size() < 2 ? 1 : 0, '0') + k));
            register_output_port(*outs.back());
        }
    }
    void external_value_transition(Port& port, const ValueMessage& m) override
    {
        CBuffer::external_value_transition(port, m);
        if (!(port == in) && (first < 0 || free.back() < first))
            first = free.back();
    }
    void output_function(MessageDeliverer& d) override
    {
        d.insert_value(this, *outs[free.front() - first], Job{queue.front(), free.front(), due});
    }
    std::int32_t first;
    std::vector<std::unique_ptr<ValuePort<Job>>> outs;
};

class CServer : public CTimed
{
public:
    CServer(const std::string& name, int stage, double speed, int steps)
        : CTimed(name), stage(stage), speed(speed), steps(steps), step(0), me(next_server++), job(-1)
    {
        register_input_port(in);
        register_output_port(out);
        register_output_port(done);
        due = 0;                                 // 처음에 비었음을 알린다
    }
    void external_value_transition(Port&, const ValueMessage& m) override
    {
        events++;
        const Job j = m.as<Job>().value();
        now = j.at;                              // 남은 시간은 due 에서 다시 셈하므로 저절로 흐른다
        if (j.to == me) {
            job = j.id;
            begun = now;
            need = (Tick)std::nearbyint(sizes[(std::size_t)job * 3 + stage - 1] / speed);
            step = 1;
            due = begun + need * step / steps;
        } else {
            ignored++;
        }
    }
    void output_function(MessageDeliverer& d) override
    {
        if (job >= 0 && step < steps)
            return;                              // 안쪽의 공정 단계가 끝났을 뿐이다
        d.insert_value(this, done, Ack{me, 0, due});
        if (job >= 0)
            d.insert_value(this, out, Job{job, -1, due});
    }
    void fire() override
    {
        if (job >= 0 && step < steps) {
            step++;
            due = begun + need * step / steps;
            return;
        }
        job = -1;
        due = NEVER;
    }
    int stage;
    double speed;
    int steps, step;                             // 일감 하나를 처리하는 안쪽 단계의 수. 사례에서는 1이다
    Tick begun, need;
    std::int32_t me, job;
    ValuePort<Job> in{"in"}, out{"out"};
    ValuePort<Ack> done{"done"};
};

// 서버 n개인 단을 어림 없이 원자 모델 하나로 쓴 것. 사례의 수준이 아니라 비용의 조건을 잴 때만 쓴다.
class CExact : public CTimed
{
public:
    CExact(const std::string& name, int stage, double speed, int n)
        : CTimed(name), stage(stage), speed(speed), free(n, 0)
    {
        register_input_port(in);
        register_output_port(out);
    }
    void external_value_transition(Port&, const ValueMessage& m) override
    {
        events++;
        const Job j = m.as<Job>().value();
        now = j.at;
        std::pop_heap(free.begin(), free.end(), std::greater<Tick>());
        free.back() = std::max(free.back(), now) + (Tick)std::nearbyint(sizes[(std::size_t)j.id * 3 + stage - 1] / speed);
        leaving.push_back({free.back(), j.id});
        std::push_heap(leaving.begin(), leaving.end(), std::greater<>());
        std::push_heap(free.begin(), free.end(), std::greater<Tick>());
        due = leaving.front().first;
    }
    void output_function(MessageDeliverer& d) override { d.insert_value(this, out, Job{leaving.front().second, -1, due}); }
    void fire() override
    {
        std::pop_heap(leaving.begin(), leaving.end(), std::greater<>());
        leaving.pop_back();
        due = leaving.empty() ? NEVER : leaving.front().first;
    }
    int stage;
    double speed;
    std::vector<Tick> free;
    std::vector<std::pair<Tick, std::int32_t>> leaving;
    ValuePort<Job> in{"in"}, out{"out"};
};

class CPooled : public CTimed                    // queued 가 거짓이면 대기열이 없는 지연이다
{
public:
    CPooled(const std::string& name, int stage, double rate, Tick delay, bool queued)
        : CTimed(name), stage(stage), rate(rate), delay(delay), queued(queued), free(0)
    {
        register_input_port(in);
        register_output_port(out);
    }
    void external_value_transition(Port&, const ValueMessage& m) override
    {
        events++;
        const Job j = m.as<Job>().value();
        now = j.at;
        if (queued)
            free = std::max(free, now) + (Tick)std::nearbyint(sizes[(std::size_t)j.id * 3 + stage - 1] / rate);
        leaving.push_back({(queued ? free : now) + delay, j.id});
        due = leaving.front().first;
    }
    void output_function(MessageDeliverer& d) override { d.insert_value(this, out, Job{leaving.front().second, -1, due}); }
    void fire() override { leaving.pop_front(); due = leaving.empty() ? NEVER : leaving.front().first; }
    int stage;
    double rate;
    Tick delay;
    bool queued;
    Tick free;
    std::deque<std::pair<Tick, std::int32_t>> leaving;
    ValuePort<Job> in{"in"}, out{"out"};
};

}   // namespace

SES_MODULE(Source, [](const std::string& name, const ses::Params&) -> CAtomicModel* { return new CSource(name); });
SES_MODULE(Sink, [](const std::string& name, const ses::Params&) -> CAtomicModel* { return new CSink(name); });
SES_MODULE(Buffer, [](const std::string& name, const ses::Params&) -> CAtomicModel* { return new CBuffer(name); });
SES_MODULE(Directed, [](const std::string& name, const ses::Params& p) -> CAtomicModel* {
    return new CDirected(name, (int)p.number("servers", 1));
});
SES_MODULE(Server, [](const std::string& name, const ses::Params& p) -> CAtomicModel* {
    return new CServer(name, (int)p.number("stage"), (double)p.number("speed", 1), (int)p.number("steps", 1));
});
SES_MODULE(Exact, [](const std::string& name, const ses::Params& p) -> CAtomicModel* {
    return new CExact(name, (int)p.number("stage"), (double)p.number("speed", 1), (int)p.number("servers", 1));
});
SES_MODULE(Pooled, [](const std::string& name, const ses::Params& p) -> CAtomicModel* {
    return new CPooled(name, (int)p.number("stage"), (double)p.number("rate", 1), (Tick)std::llround(p.number("delay")), true);
});
SES_MODULE(DelayOnly, [](const std::string& name, const ses::Params& p) -> CAtomicModel* {
    return new CPooled(name, (int)p.number("stage"), 1, (Tick)std::llround(p.number("delay")), false);
});

extern "C" {

// 조립하기 전에 부른다. sizes 는 (일감, 단 3개)의 행 우선이다.
void fid_load(const std::int64_t* arrive, const std::int64_t* size, int jobs)
{
    arrivals.assign(arrive, arrive + jobs);
    sizes.assign(size, size + (std::size_t)jobs * 3);
    left_at.assign(jobs, -1);
    events = ignored = 0;
}

std::int64_t fid_events() { return events; }
std::int64_t fid_ignored() { return ignored; }
void fid_left(std::int64_t* out) { std::copy(left_at.begin(), left_at.end(), out); }

}
