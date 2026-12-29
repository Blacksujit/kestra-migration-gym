"""Replace tasks that call real services with calls to the recorder (docs/specs/14-record.md).

The text is changed only where such a task is, so the rest of the flow reaches the server as the user wrote it.
"""
import json
import re
from typing import NamedTuple

import yaml

HTTP_REQUEST = "io.kestra.plugin.core.http.Request"
PLUGIN_TYPE = re.compile(r"[a-zA-Z]\w*(\.\w+)+")
RECORDER_URL = re.compile(r"http://(?:localhost|127\.0\.0\.1):9000(?=[/?\"'\s]|$)", re.M)

TASK_LISTS = {"tasks", "errors", "finally", "afterExecution", "then", "else", "defaults"}
# They decide if and when the task runs, so they stay on the task.
KEPT = ("runIf", "disabled", "retry", "timeout", "allowFailure", "allowWarning", "logLevel", "description", "dependsOn")
# Settings of the server or the plugin, which mean nothing to the recorder.
LEFT_OUT = ("version", "workerGroup", "workerSelector", "taskCache", "assets", "logToFile", "policyRefs",
            "pluginDefaultsRef")
# What only the real server or the real task has. It is sent by name, so a changed name still shows.
UNKNOWN_HERE = re.compile(
    r"\{\{-?\s*(?:(?P<call>secret|kv)\(\s*(?P<q>['\"])(?P<name>[^'\"{}]+)(?P=q)\s*\)"
    r"|(?P<path>(?:envs|globals|outputFiles)\.[\w.-]+|workingDir|outputDir))\s*-?\}\}")
EXPRESSION = re.compile(r"\{[{%].*[%}]\}", re.S)  # to the last end mark: too much text is safe, too little is not
OUTPUTS = re.compile(r"(?<![\w.])outputs\b\s*(?:\.\s*(?P<a>[\w-]+)|\[\s*(['\"])(?P<b>[^'\"]+)\2\s*\])?")
NULL, TEXT, MERGE = ("tag:yaml.org,2002:" + name for name in ("null", "str", "merge"))


class CannotRecord(Exception):
    """The flow cannot be recorded without guessing. The text says why and what to do."""


class Scalar(NamedTuple):
    value: str
    is_text: bool  # False for a number, a date, yes or no, which has to stay without quotes


class Task(NamedTuple):
    id: str
    type: str
    names: frozenset  # the properties that are sent
    left_out: tuple


class Default(NamedTuple):
    type: str
    forced: bool
    values: dict


def record(source, allowed, new):
    """Return (source, tasks): the flow with a call to the recorder for each outside task, and those tasks.

    `new` is True for the migrated flow. 2.x has no `pluginDefaults`, so that section is left for it to judge.
    """
    try:
        return _record(source, allowed, new)
    except RecursionError:
        raise CannotRecord("an alias (*) points back to itself") from None


def _record(source, allowed, new):
    root = yaml.compose(source, Loader=yaml.SafeLoader)
    found = list(_outside(root, allowed, ()))
    if not found:
        return source, []
    nodes = {id(node): node for node, _ in found}
    if len(nodes) < len(found):
        raise CannotRecord("a task is used twice with an alias (*). Write it out in both places")
    trees = {key: _tree(node) for key, node in nodes.items()}
    for tree in trees.values():
        name = tree.get("id")
        if not isinstance(name, Scalar) or not re.fullmatch(r"[\w-]+", name.value, re.ASCII):
            raise CannotRecord(f"a task of type {tree['type'].value} needs a plain text 'id'")
    wanted, edits, tasks = {}, [], []
    section = None if new else _entry(root, "pluginDefaults")
    if section and section[1].tag != NULL:
        trees, kept = _with_defaults(root, section[1], trees)
        wanted[id(section[1])] = kept
        edits.append((section[0].start_mark.index, _end(source, section[1]), '"pluginDefaults": ' + _yaml(kept)))
    for key, node in nodes.items():
        wanted[key], task = _request(trees[key])
        tasks.append(task)
        edits.append((node.start_mark.index, _end(source, node), _yaml(wanted[key])))
    for start, end, text in sorted(edits, reverse=True):  # the last one first, so positions stay right
        source = source[:start] + text + source[end:]
    try:
        after = yaml.compose(source, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        after = None
    if after is None or not _unchanged(root, after, wanted, set()):
        raise CannotRecord("the outside tasks cannot be replaced without changing the rest of the file. An anchor (&) "
                           "in one of them is a possible reason. Replace them by hand")
    _refuse_outputs(after, {name for _, parents in found for name in parents} | {task.id for task in tasks})
    return source, tasks


# --- read the flow ----------------------------------------------------------------------------------

def _entry(node, name):
    """The (key, value) nodes of a property, or None. YAML takes the last one if it is there twice."""
    pairs = node.value if isinstance(node, yaml.MappingNode) else []
    return next((pair for pair in reversed(pairs) if pair[0].value == name), None)


def _type(node):
    pair = _entry(node, "type")
    is_type = pair and isinstance(pair[1], yaml.ScalarNode) and PLUGIN_TYPE.fullmatch(pair[1].value)
    return pair[1].value if is_type else None


def _outside(node, allowed, parents):
    """The tasks below `node` that must not run here, each with the ids of the tasks around it."""
    for key, value in node.value if isinstance(node, yaml.MappingNode) else []:
        lists = [value] if isinstance(key, yaml.ScalarNode) and key.value in TASK_LISTS else []
        if key.value == "cases" and isinstance(value, yaml.MappingNode):
            lists = [case for _, case in value.value]
        items = [item for part in lists if isinstance(part, yaml.SequenceNode) for item in part.value]
        for item in items + ([value] if key.value == "task" else []):
            kind, uri = _type(item), _entry(item, "uri")
            to_recorder = uri is None or isinstance(uri[1], yaml.ScalarNode) and RECORDER_URL.match(uri[1].value)
            if kind and (kind not in allowed or kind == HTTP_REQUEST and not to_recorder):
                if any(_outside(item, set(), ())):
                    raise CannotRecord(f"a task of type {kind} holds other tasks. Replace it by hand in both files")
                yield item, parents
            else:
                name = _entry(item, "id")
                yield from _outside(item, allowed, (*parents, name[1].value) if name else parents)


def _tree(node, inside=None):
    """A node as dicts, lists and Scalars, with every value as it was written."""
    start, end = node.start_mark.index, node.end_mark.index
    if inside and not inside[0] <= start <= end <= inside[1]:
        raise CannotRecord("a task or its defaults use an alias (*). Write the value out")
    if isinstance(node, yaml.ScalarNode):
        return None if node.tag == NULL else Scalar(node.value, node.tag == TEXT)
    if isinstance(node, yaml.SequenceNode):
        return [_tree(item, (start, end)) for item in node.value]
    if any(key.tag == MERGE for key, _ in node.value):
        raise CannotRecord("a task or its defaults use a merge key (<<). Write the properties out")
    if not all(isinstance(key, yaml.ScalarNode) for key, _ in node.value):
        raise CannotRecord("a task has a property name that is not a text")
    return {key.value: _tree(value, (start, end)) for key, value in node.value}


def _end(source, node):
    """Where the text of a node ends. The end mark of a block is after the comments and empty lines that follow it."""
    last = node
    while isinstance(last, yaml.CollectionNode) and not last.flow_style and last.value:
        last = last.value[-1]
        last = last[1] if isinstance(last, tuple) else last
    start = node.start_mark.index
    return start + len(source[start:last.end_mark.index].rstrip())


# --- the plugin defaults of 1.3 ---------------------------------------------------------------------

def _with_defaults(root, section, trees):
    """Return (trees, kept): the tasks with their defaults, and the entries that are for other tasks."""
    if not isinstance(section, yaml.SequenceNode):
        raise CannotRecord("the 'pluginDefaults' are not understood: expected a list")
    others = set(_other_types(root, {id(section), *trees}))
    kept, used = [], []
    for node in section.value:
        tree, kind = _tree(node), _type(node)
        values = (tree.get("values") if kind else None) or {}
        if not kind or not isinstance(values, dict):
            raise CannotRecord("an entry of 'pluginDefaults' is not understood: expected a type and values")
        if "ref" in tree:
            raise CannotRecord(f"the 'pluginDefaults' of {kind} have a 'ref', which is not supported. "
                               "Write the values into the tasks")
        in_tasks = any(name.startswith(kind) for name in _types(list(trees.values())))
        elsewhere = any(name.startswith(kind) for name in others)
        if in_tasks and elsewhere or HTTP_REQUEST.startswith(kind):
            raise CannotRecord(f"the 'pluginDefaults' of {kind} also matches a task that is not recorded, or the calls "
                               "to the recorder. Write its values into the tasks")
        if not in_tasks and not elsewhere:
            raise CannotRecord(f"the 'pluginDefaults' of {kind} matches no task here. It can be another name of a type "
                               "that is used. Use that name, or remove the entry")
        if in_tasks:
            forced = tree.get("forced")
            used.append(Default(kind, isinstance(forced, Scalar) and forced.value.lower() == "true", values))
        else:
            kept.append(tree)
    merged = {key: _default(tree, used) for key, tree in trees.items()}
    for key, tree in trees.items():
        if merged[key] != _default(tree, used[::-1]):  # 1.3 goes through the types in no fixed order
            raise CannotRecord(f"two entries of 'pluginDefaults' set the same property of {tree['id'].value} in "
                               "different ways. Write the values into the task")
    return merged, kept


def _other_types(node, skip):
    if id(node) in skip:
        return
    if kind := _type(node):
        yield kind
    for part in node.value if isinstance(node, yaml.CollectionNode) else []:
        yield from _other_types(part[1] if isinstance(part, tuple) else part, skip | {id(node)})


def _types(tree):
    kind = tree.get("type") if isinstance(tree, dict) else None
    if isinstance(kind, Scalar) and PLUGIN_TYPE.fullmatch(kind.value):
        yield kind.value
    for part in tree.values() if isinstance(tree, dict) else tree if type(tree) is list else ():
        yield from _types(part)


def _default(tree, defaults):
    for forced in (False, True):
        tree = _apply(tree, [default for default in defaults if default.forced == forced])
    return tree


def _apply(tree, defaults):
    """PluginDefaultService.recursiveDefaults of 1.3.52: also for a typed value inside a task, such as a taskRunner."""
    if type(tree) is list:
        return [_apply(part, defaults) for part in tree]
    if not isinstance(tree, dict) or not defaults:
        return tree
    tree = {key: _apply(value, defaults) for key, value in tree.items()}
    kind = tree.get("type")
    matching = [default for default in defaults if isinstance(kind, Scalar) and kind.value.startswith(default.type)]
    for default in matching:
        tree = _merge(tree, default.values) if default.forced else _merge(default.values, tree)
    rest = [default for default in defaults if default not in matching]
    return {key: _apply(value, rest) for key, value in tree.items()} if matching and rest else tree


def _merge(a, b):
    """MapUtils.deepMerge of 1.3.52: `b` wins, lists are joined."""
    if a is None or b is None:
        return b if a is None else a
    if isinstance(a, dict) and isinstance(b, dict):
        return {key: _merge(a.get(key), b.get(key)) for key in dict.fromkeys([*a, *b])}
    if type(a) is list and type(b) is list:
        return a + [part for part in b if part not in a]
    return b


# --- write the request ------------------------------------------------------------------------------

def _request(tree):
    """Return the http.Request for a task, and the Task that describes it."""
    name, kind = tree["id"].value, tree["type"].value
    sent = {key: value for key, value in tree.items() if key not in ("id", "type", *KEPT, *LEFT_OUT)}
    lines = dict(_lines(sent, ""))
    request = {"id": name, "type": HTTP_REQUEST, "uri": f"http://localhost:9000/{name}", "method": "POST",
               "contentType": "text/plain"}
    if lines:
        request["body"] = "\n".join(f"{key}={_masked(lines[key])}" for key in sorted(lines))
    request = {key: Scalar(value, True) for key, value in request.items()}
    request |= {key: tree[key] for key in KEPT if tree.get(key) is not None}
    return request, Task(name, kind, frozenset(lines), tuple(key for key in LEFT_OUT if key in tree))


def _lines(tree, path):
    if isinstance(tree, dict) and (tree or not path):
        for key, value in tree.items():
            if value is not None:  # for Kestra the same as a property that is not there
                yield from _lines(value, f"{path}.{key}" if path else key)
    elif type(tree) is list and tree:
        for n, value in enumerate(tree):
            yield from _lines(value, f"{path}[{n}]")
    else:
        yield path, tree.value if isinstance(tree, Scalar) else "null" if tree is None else json.dumps(tree)


def _masked(text):
    return UNKNOWN_HERE.sub(lambda m: f"<{m['call']} {m['name']}>" if m["call"] else f"<{m['path']}>", text)


def _yaml(tree):
    """One line of YAML. It is JSON, but a value without quotes stays as the user wrote it."""
    if isinstance(tree, dict):
        return "{" + ", ".join(f"{json.dumps(key, ensure_ascii=False)}: {_yaml(value)}" for key, value in tree.items()) + "}"
    if type(tree) is list:
        return "[" + ", ".join(map(_yaml, tree)) + "]"
    if tree is None:
        return "null"
    return json.dumps(tree.value, ensure_ascii=False) if tree.is_text else tree.value


# --- check the result -------------------------------------------------------------------------------

def _unchanged(old, new, wanted, seen):
    if id(old) in wanted:
        return _tree(new) == wanted[id(old)]
    if (id(old), id(new)) in seen:
        return True
    seen.add((id(old), id(new)))
    if old.tag != new.tag or type(old) is not type(new):
        return False
    if isinstance(old, yaml.ScalarNode):
        return old.value == new.value
    pairs = zip(old.value, new.value)
    if isinstance(old, yaml.MappingNode):
        pairs = [pair for a, b in pairs for pair in zip(a, b)]
    return len(old.value) == len(new.value) and all(_unchanged(a, b, wanted, seen) for a, b in pairs)


def _refuse_outputs(root, recorded):
    nodes, seen = [root], set()
    while nodes:
        node = nodes.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.CollectionNode):
            for part in node.value:
                nodes += part if isinstance(part, tuple) else [part]
            continue
        expression = EXPRESSION.search(node.value)
        for match in OUTPUTS.finditer(expression[0]) if expression else ():
            name = match["a"] or match["b"]
            if name is None or name in recorded or name.split("-")[0] in recorded:
                raise CannotRecord(f"the flow reads {match[0].strip()!r}, and a recorded task has no real outputs "
                                   f"(recorded: {', '.join(sorted(recorded))}). Replace that task by hand in both files")


def judged(flow, allowed):
    """The migrated flow without the `pluginDefaults` that can only be for recorded tasks. 2.x does not use them."""
    section = flow.get("pluginDefaults")
    if not isinstance(section, list):
        return flow

    def harmless(entry):
        kind = entry.get("type") if isinstance(entry, dict) else None
        return isinstance(kind, str) and not any(name.startswith(kind) for name in allowed)
    return {**flow, "pluginDefaults": [entry for entry in section if not harmless(entry)]}


# --- what to tell the user --------------------------------------------------------------------------

def notes(old, new, calls):
    """What the verdict does not cover. `calls` are the recorded calls of the original."""
    if not old and not new:
        return []
    before, after = ({task.id: task for task in tasks} for tasks in (old, new))
    names = list(dict.fromkeys([*before, *after]))
    lines = [f"Recorded, not run: {', '.join(names)}. Their properties were compared, the tasks themselves were not tested."]
    for name in names:
        a, b = before.get(name), after.get(name)
        if a and b and a.type != b.type:
            lines.append(f"{name}: the type changed from {a.type} to {b.type}. This is not counted as a difference.")
        if a and b and a.names != b.names:
            sides = [f"Only {side}: {', '.join(sorted(rest))}." for side, rest in (
                ("original", a.names - b.names), ("migrated", b.names - a.names)) if rest]
            lines.append(f"{name}: other property names. {' '.join(sides)} This command cannot know if they mean the same.")
        left_out = dict.fromkeys([*(a.left_out if a else ()), *(b.left_out if b else ())])
        if left_out:
            lines.append(f"{name}: {', '.join(map(repr, left_out))} is not compared.")
        if a and not any(re.match(rf"POST /{re.escape(name)}(?![\w-])", call) for call in calls):
            lines.append(f"Not tested: {name} was never called by the original.")
    return lines
