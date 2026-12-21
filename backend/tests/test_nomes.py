from app.nomes import casar_nome, chave_pessoa, nome_pessoa

C = ["Raul Gusmao de Pinho", "Tadeu Henrique B da Rocha", "Odair A de Moura", "Jose Ivo da Costa Lima", "Jose Ivan da Costa"]


def test_maiusculo_sem_acento():
    assert casar_nome("RAUL GUSMÃO DE PINHO", C) == "Raul Gusmao de Pinho"


def test_letra_trocada():
    assert casar_nome("RAUZ GUSMAO DE PINHO", ["Raul Gusmao de Pinho"]) == "Raul Gusmao de Pinho"


def test_inicial():
    assert casar_nome("TADEU HENRIQUE BARRETO DA ROCHA", C) == "Tadeu Henrique B da Rocha"


def test_inicial_2():
    assert casar_nome("ODAIR ALVES DE MOURA", C) == "Odair A de Moura"


def test_nome_curto_contido():
    assert casar_nome("RAUL GUSMAO DE PINHO", ["Raul Gusmao"]) == "Raul Gusmao"


def test_nao_casa():
    assert casar_nome("JOSE CARLOS DA COSTA", C) is None


def test_ambiguo():
    assert casar_nome("JOSE DA COSTA", C) is None


def test_funcoes_movidas():
    assert nome_pessoa("  joão  DA silva ") == "João da Silva"
    assert chave_pessoa("João da Silva") == chave_pessoa("joao silva")
