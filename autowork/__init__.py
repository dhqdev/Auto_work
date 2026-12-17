"""Auto_work: busca vagas, gera documentos sob medida e se candidata, com IA via OpenRouter."""

from importlib.metadata import PackageNotFoundError, version

try:
    # A versão vem do pacote instalado; o GitHub Actions grava nela a tag criada a cada push na main.
    __version__ = version("autowork")
except PackageNotFoundError:  # rodando direto do código-fonte, sem instalar
    __version__ = "0.0.0-dev"
