"""The form that carries flow inputs, and the flows of the inputs probe."""
import re
from email import message_from_bytes

import pytest
import yaml

from kmgym import inputs, probe


def parse(fields):
    body, content_type = probe.form(fields)
    message = message_from_bytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    return [(p.get_param("name", header="content-disposition"), p.get_payload(decode=True).decode())
            for p in message.get_payload()]


def test_without_inputs_the_request_is_the_same_as_before():
    assert probe.form([]) == (b"--probe--\r\n", "multipart/form-data; boundary=probe")


@pytest.mark.parametrize("value", ["", "a=b", 'say "hi"', "é ☃", "x\r\n--probe--\r\n", "--probe\r\n\r\n", "a\r\nb\nc", inputs.TEXT])
def test_a_value_arrives_unchanged_and_cannot_add_a_field(value):
    assert parse([("customer", value), ("limit", "5")]) == [("customer", value), ("limit", "5")]


@pytest.mark.parametrize("name", ['a"; x="b', "a\r\nX: y", "a\nb"])
def test_a_name_cannot_change_the_form(name):
    with pytest.raises(ValueError):
        probe.form([(name, "1")])


@pytest.mark.parametrize("major", ["v1", "v2"])
@pytest.mark.parametrize("name", inputs.CASES)
def test_every_case_is_a_flow_with_the_inputs_it_names(name, major):
    section, body, fields, _ = inputs.CASES[name]
    flow = yaml.safe_load(inputs.flow(name, major))
    declared = {i["id"]: i["type"] for i in flow["inputs"]}
    assert set(re.findall(r"inputs\.([\w.]+?)(?:\.k)? ", body)) == set(declared)
    assert {n for n, _ in fields} - set(declared) == ({"ghost"} if name == "unknown_name" else set())
    assert ("BOOLEAN" in declared.values()) == (major == "v1" and section is inputs.BASIC)
