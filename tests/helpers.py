from assistant.agent import Step, ToolCall


class Script:
    """A fake model that plays back prepared steps and records what it was shown."""

    def __init__(self, *steps):
        self.steps, self.i, self.seen = list(steps), 0, []

    def step(self, system, messages, tools):
        self.seen.append(list(messages))
        s = self.steps[min(self.i, len(self.steps) - 1)]
        self.i += 1
        return s(messages) if callable(s) else s


def say(text):
    return Step(text=text)


def call(name, **args):
    return Step(tool_calls=[ToolCall(name, args)])


QUOTE = dict(reg_no="MH04AB1234", vehicle_type="car", manufacture_year=2022, idv=500000, ncb_percent=0, add_ons=["zero_dep"])
