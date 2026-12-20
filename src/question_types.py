# satu hop = satu sisi graf yang dilalui, termasuk sisi ke nilai literal
HOP = {
    "Relate", "QueryAttr", "QueryAttrUnderCondition",
    "QueryAttrQualifier", "QueryRelationQualifier",
}
CONSTRAINT = {
    "FilterYear", "FilterDate", "FilterNum", "QueryAttrUnderCondition",
    "QFilterStr", "QFilterNum", "QFilterYear", "QFilterDate",
}
# "What" dan "QueryName" adalah dua nama untuk fungsi penutup yang sama
SIMPLE = {"Find", "Relate", "FilterConcept", "QueryAttr", "What", "QueryName"}


def count_hops(program):
    """Jumlah sisi graf pada jalur terpanjang menuju jawaban.

    Sisi yang hanya memperjelas entitas bernama ikut dihitung. Tanpa sisi
    itu, val.json tidak memiliki soal 3 hop.
    """
    depth = []
    for step in program:
        before = max((depth[i] for i in step["dependencies"]), default=0)
        depth.append(before + (step["function"] in HOP))
    return depth[-1]


def question_type(program):
    functions = {step["function"] for step in program}
    # soal ya/tidak dan soal yang menanyakan nama relasi dikeluarkan
    if "QueryRelation" in functions or any(
            f.startswith("Verify") for f in functions):
        return "lainnya"
    if "SelectBetween" in functions:
        return "perbandingan"
    if "Count" in functions:
        return "agregasi"
    hops = count_hops(program)
    if hops >= 3:
        return "3-hop+"
    if functions & CONSTRAINT:
        return "kendala"
    if functions <= SIMPLE and hops in (1, 2):
        return f"{hops}-hop"
    return "lainnya"