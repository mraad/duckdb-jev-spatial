"""Migrate the NorthSea sample metadata from Ossie 0.2.0.dev0 to 0.3.0.dev0, in place.

Usage: python migrate_sample.py data/NorthSea
It rewrites NorthSea.ossie.yaml and NorthSea.ontology.yaml and writes NorthSea.mapping.yaml.
The changes are those of core-spec/spec.md and ontology/ontology.md (apache/ossie), "Version history".
"""
import json
import sys
from pathlib import Path

import yaml

VERSION = "0.3.0.dev0"


class Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def dump(doc):  # the options that wrote the 0.2 files: they reproduce them byte for byte
    return yaml.dump(doc, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=100)


def model_03(obj):
    if isinstance(obj, list):
        return [model_03(v) for v in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for key, value in obj.items():
        if key == "custom_extensions":  # renamed; data is an object; the vendor is ESRI
            assert all(e["vendor_name"] == "ARCGIS" for e in value), value
            out["nonportable_extensions"] = [{"vendor_name": "ESRI", "data": json.loads(e["data"])} for e in value]
        elif key == "expression" and isinstance(value, dict) and "dialects" in value:
            [entry] = value["dialects"]
            assert entry["dialect"] == "ANSI_SQL" and set(value) == {"dialects"}, value
            sql = entry["expression"]
            # a column name is portable OSSIE_SQL_2026; a relation query with ST_ functions is DuckDB SQL
            out[key] = {"sql": sql} if sql.isidentifier() else {
                "nonportable_dialects": [{"dialect": "DUCKDB", "expression": sql}]}
        else:
            out[key] = model_03(value)
    return out


def formula_03(text):  # ontology formulas compare with == and !=
    return text.replace(" = ", " == ").replace(" <> ", " != ")


def main(folder):
    folder = Path(folder)
    model_path, ontology_path = folder / "NorthSea.ossie.yaml", folder / "NorthSea.ontology.yaml"
    model, ontology = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in (model_path, ontology_path))
    assert model["version"] == ontology["version"] == "0.2.0.dev0", "the sample is not at 0.2.0.dev0"
    old_model = model
    model = model_03(model) | {"version": VERSION}
    model = {k: model[k] for k in old_model}  # the key order of the file stays
    [mapping] = ontology.pop("ontology_mappings")  # deprecated: a mapping is its own document
    assert mapping["semantic_model"] == old_model and set(mapping) == {"name", "semantic_model", "concept_mappings"}
    ontology["version"] = VERSION
    for concept in ontology["ontology"]:
        for key in ("derived_by", "requires"):
            if key in concept:
                concept[key] = [formula_03(f) for f in concept[key]]
    name = model["name"]
    mapping_doc = {
        "version": VERSION, "name": mapping["name"],
        "ontology_ref": {"name": name, "iri": f"./{name}.ontology.yaml"},
        "semantic_model_ref": {"name": name, "iri": f"./{name}.ossie.yaml"},
        "concept_mappings": mapping["concept_mappings"],
    }
    for path, doc in ((model_path, model), (ontology_path, ontology), (folder / "NorthSea.mapping.yaml", mapping_doc)):
        path.write_text(dump(doc), encoding="utf-8")
        print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1])
