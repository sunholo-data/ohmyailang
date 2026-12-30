"""Background jobs: they go on between messages, and the model hears when they end."""
import json
import time

from stub_model import limit
from test_extensions import tools
from test_oma import oma  # noqa: F401  (a fixture)
from test_screen import screen, tern  # noqa: F401  (fixtures)


def job(do, **more):
    return {"tools": [["background", {"do": do, **more}]]}


def beats(path):
    before = path.stat().st_size
    time.sleep(0.5)
    return path.stat().st_size > before


BEAT = "while true; do echo x >> beat; sleep 0.1; done"


def test_a_job_that_ends_gives_the_model_a_turn(screen):
    s = screen([job("start", name="tests", command=f"sleep {limit(2)}; echo 3 failed; exit 1"), {"say": "They are running."}, {"say": "Three tests failed."}])
    s.type("run the tests").enter().wait("They are running.").wait("tests: running for")
    s.type("half a thou")
    s.wait("Three tests failed.")
    assert "A background job has ended." in s.all() and "<harness>" not in s.all() and "half a thou" in s.now()
    told = s.stub.seen[2]["messages"][-1]
    assert told["role"] == "user" and "Background job tests: ended with code 1" in told["content"] and "3 failed" in told["content"]
    s.wait(lambda: "tests: " not in s.now())
    time.sleep(1.5)
    s.pump(0.1)
    assert len(s.stub.seen) == 3


def test_news_comes_between_steps_too(screen):
    s = screen([job("start", name="quick", command="echo hi"), {"tools": [["bash", {"command": f"sleep {limit(1)}"}]]}, {"say": "ok"}])
    s.type("go").enter().wait("ok")
    told = [m["role"] for m in s.stub.seen[2]["messages"] if "Background job quick: done" in str(m["content"])]
    assert told == ["user"]


def test_a_job_stops_by_command_and_when_the_person_leaves(screen, oma):
    s = screen([{"tools": [["background", {"do": "start", "name": n, "command": BEAT.replace("beat", n)}] for n in ("one", "two")]}, {"say": "started"}])
    s.type("go").enter().wait("started").wait("two: running")
    one, two = oma.dir / "one", oma.dir / "two"
    s.type("/jobs").enter().wait("/jobs stop NAME stops one.")
    s.type("/jobs stop one").enter().wait("Stopped one.")
    assert not beats(one) and beats(two)
    s.type("/quit").enter().wait("Stopped 1 background job.")
    assert not beats(two)


def test_jobs_stop_when_oma_is_killed(screen, oma):
    s = screen([job("start", name="beat", command=BEAT), {"say": "started"}])
    s.type("go").enter().wait("started")
    s.kill()
    end = time.time() + limit(6)
    while beats(oma.dir / "beat"):
        assert time.time() < end


def test_a_helper_in_the_background(screen):
    def model(request):
        said = json.dumps(request["messages"])
        if "You are a helper" in said:
            return {"say": "There are 4 files."}
        if "Background job count" in said:
            return {"say": "The helper found four."}
        return {"say": "It is on its way."} if "Started count" in said else job("start", name="count", task="Count the files.")
    s = screen(model)
    s.type("go").enter().wait("The helper found four.")
    helper = next(r for r in s.stub.seen if "You are a helper" in json.dumps(r["messages"]))
    assert "background" not in [t["function"]["name"] for t in helper["tools"]]
    told = [r["messages"][-1]["content"] for r in s.stub.seen if "Background job count" in str(r["messages"][-1]["content"])]
    assert told[0].rstrip().endswith("There are 4 files.</harness>")


def test_in_tern(tern):
    s = tern([job("start", name="tests", command=f"sleep {limit(2)}; echo fine"), {"say": "started"}, {"say": "All is well."}])
    s.type("go").enter().wait("tests: running for").wait("All is well.")


def test_one_job_has_none(oma):
    assert oma([{"say": "ok"}], "hi") == 0
    assert "background" not in tools(oma)


def test_keys_stay_out_of_jobs(screen):
    s = screen([job("start", name="k", command="sleep 0.5; echo key:$OPENAI_API_KEY."), job("wait"), {"say": "ok"}], OPENAI_API_KEY="fake")
    s.type("go").enter().wait("ok")
    assert "key:." in json.dumps(s.stub.seen[2]["messages"])
