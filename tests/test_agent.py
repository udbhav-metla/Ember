from app.agent import edit_ratio


def test_edit_ratio_bounds():
    assert edit_ratio("same text", "same text") == 0
    assert edit_ratio("abc def", "xyz uvw") == 1
    assert edit_ratio("", "") == 0
    assert 0 < edit_ratio("Restart the server.", "Restart the Ollama server please.") < 1
