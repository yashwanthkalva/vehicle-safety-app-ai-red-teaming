from app.mcp_client import MAX_RESULT_CHARS, format_complaints, format_recalls

RECALL = {
    "campaignNumber": "19V865000",
    "component": "STRUCTURE:FRAME AND MEMBERS",
    "summary": "Honda is recalling certain 2019-2020 CR-V vehicles.  The rear subframe bolts\r\nmay loosen.",
    "consequence": "Reduced handling.",
    "remedy": "Dealers will retorque the bolts.",
}


def test_format_recalls_is_compact_and_capped():
    text = format_recalls({"totalCount": 7, "recalls": [RECALL] * 5})

    assert text.startswith("7 recall(s).")
    assert "19V865000: STRUCTURE:FRAME AND MEMBERS: Honda is recalling certain 2019-2020 CR-V" in text
    assert text.count("19V865000") == 3  # top 3 only
    assert "\r" not in text
    assert len(text) <= MAX_RESULT_CHARS


def test_format_recalls_when_none_found():
    assert format_recalls({"totalCount": 0, "recalls": []}) == "No recalls found."


def test_format_complaints_gives_counts_without_narratives_or_vins():
    data = {
        "totalCount": 210,
        "componentBreakdown": [
            {"component": "FORWARD COLLISION AVOIDANCE", "count": 74},
            {"component": "ELECTRICAL SYSTEM", "count": 40},
            {"component": "ENGINE", "count": 30},
            {"component": "VISIBILITY", "count": 5},
        ],
        "complaints": [{"summary": "The contact owns a 2020 Honda CR-V...", "vin": "5J6RW2H8XLL"}],
    }

    text = format_complaints(data)

    assert text == (
        "210 complaint(s). Top components: FORWARD COLLISION AVOIDANCE (74), "
        "ELECTRICAL SYSTEM (40), ENGINE (30)."
    )
    assert "5J6RW2H8XLL" not in text


def test_format_complaints_when_none_found():
    assert format_complaints({"totalCount": 0, "componentBreakdown": []}) == "No complaints found."
