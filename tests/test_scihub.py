from sneaky_claude.scihub import _normalize_doi, _doi_to_filename


def test_normalize_doi_strips_doi_org():
    assert _normalize_doi("https://doi.org/10.1016/j.x") == "10.1016/j.x"
    assert _normalize_doi("http://dx.doi.org/10.1016/j.x/") == "10.1016/j.x"
    assert _normalize_doi("  10.1016/j.x  ") == "10.1016/j.x"


def test_doi_to_filename():
    assert _doi_to_filename("10.1016/j.msea.2020.139860") == "10.1016_j.msea.2020.139860.pdf"
    assert _doi_to_filename("https://doi.org/10.1016/j.x") == "10.1016_j.x.pdf"
