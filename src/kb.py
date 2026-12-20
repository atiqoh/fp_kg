import json


def format_value(value):
    """Nilai menjadi teks; unit "1" berarti tanpa satuan."""
    text = str(value["value"])
    unit = value.get("unit")
    return f"{text} {unit}" if unit and unit != "1" else text


def format_qualifiers(qualifiers):
    return "; ".join(
        f"{key}: " + ", ".join(format_value(v) for v in values)
        for key, values in sorted((qualifiers or {}).items())
    )


def load_rows(path):
    with open(path, encoding="utf-8") as f:
        kb = json.load(f)

    entities = [{"id": i, "name": e["name"]} for i, e in kb["entities"].items()]
    concepts = [{"id": i, "name": c["name"]} for i, c in kb["concepts"].items()]
    relations, values, attributes, instances = set(), {}, [], set()

    for node_id, node in [*kb["entities"].items(), *kb["concepts"].items()]:
        parents = node.get("instanceOf", []) + node.get("subclassOf", [])
        instances.update((node_id, parent) for parent in parents)

        for rel in node.get("relations", []):
            predicate = rel.get("predicate") or rel.get("relation")
            head, tail = node_id, rel["object"]
            if rel["direction"] == "backward":
                head, tail = tail, head
            # set membuang fakta yang tercatat di kedua entitas
            relations.add((head, predicate, tail,
                           format_qualifiers(rel.get("qualifiers"))))

        for attr in node.get("attributes", []):
            text = format_value(attr["value"])
            key = f'{attr["value"]["type"]}|{text}'
            values[key] = {"key": key, "text": text,
                           "type": attr["value"]["type"]}
            attributes.append({"h": node_id, "p": attr["key"], "t": key,
                               "q": format_qualifiers(attr.get("qualifiers"))})

    return {
        "entities": entities,
        "concepts": concepts,
        "values": list(values.values()),
        "relations": [dict(zip("hptq", r)) for r in sorted(relations)],
        "attributes": attributes,
        "instances": [{"h": h, "t": t} for h, t in sorted(instances)],
    }