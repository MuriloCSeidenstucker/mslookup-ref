from src.utils.device_search_tokens import (
    DESC_NORM_VERSION,
    expand_head_synonyms,
    extract_product_tokens_v2,
    extract_technical_traits,
    normalize_tender_description,
    phonetic_key,
    trait_compatibility,
)


def test_normalize_tender_description_strips_admin_and_keeps_core():
    raw = (
        "(Exclusivo ME) - AGULHA HIPODERMICA 25X7 DESC. ESTERIL, "
        "DEVERA CONSTAR NUMERO DO LOTE, DATA DE FABRICACAO E REGISTRO NA ANVISA"
    )
    norm = normalize_tender_description(raw)
    assert "exclusivo me" not in norm
    assert "devera constar" not in norm
    assert "anvisa" not in norm
    assert "agulha hipodermica" in norm
    assert "descartavel" in norm

    head, all_toks = extract_product_tokens_v2(raw)
    assert head[:2] == ["agulha", "hipodermica"]
    assert "descartavel" in all_toks
    assert "esteril" in all_toks
    assert DESC_NORM_VERSION == "desc_norm_v2"


def test_extract_product_tokens_v2_retains_critical_nouns():
    head_balao, _ = extract_product_tokens_v2("Fio de sutura nylon 3-0 com agulha")
    assert "fio" in head_balao
    assert "sutura" in head_balao
    assert "agulha" in head_balao

    head_sonda, _ = extract_product_tokens_v2(
        "Sonda Foley 2 vias com balao 30ml esteril"
    )
    assert "sonda" in head_sonda
    assert "foley" in head_sonda
    assert "balao" in head_sonda


def test_extract_technical_traits_handles_negations_first():
    t_non_sterile = extract_technical_traits(
        "Luva de procedimento nao cirurgico em vinil sem po nao esteril"
    )
    assert t_non_sterile.sterility == "non_sterile"
    assert t_non_sterile.surgical_scope == "non_surgical"
    assert t_non_sterile.latex == "latex_free"
    assert t_non_sterile.powder == "powder_free"

    t_allergy = extract_technical_traits(
        "Luva nitrilica indicada para alergicos ao latex powder-free"
    )
    assert t_allergy.latex == "latex_free"
    assert t_allergy.powder == "powder_free"

    t_sterile_latex = extract_technical_traits(
        "Luva cirurgica de latex natural com po esteril"
    )
    assert t_sterile_latex.sterility == "sterile"
    assert t_sterile_latex.surgical_scope == "surgical"
    assert t_sterile_latex.latex == "latex"
    assert t_sterile_latex.powder == "powdered"

    m, c, _ = trait_compatibility(t_non_sterile, t_sterile_latex)
    assert m == 0
    assert c == 4


def test_phonetic_key_and_synonyms():
    assert phonetic_key("DELLAMED") == phonetic_key("DELAMED")
    assert phonetic_key("MYKATOS") == phonetic_key("MIKATOS")
    prim, _ = expand_head_synonyms(["aparelho", "pressao", "aneroide"])
    assert "esfigmomanometro" in prim
