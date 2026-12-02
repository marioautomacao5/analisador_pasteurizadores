# Instalação rápida

1. Extraia o conteúdo deste pacote na raiz do projeto `analisador_pasteurizadores`.
2. Não substitua arquivos existentes. Os arquivos deste pacote são adicionais.
3. Ative o ambiente virtual e instale as dependências:
   `.\.venv-1\Scripts\Activate.ps1`
   `python -m pip install -r .equirements-ui.txt`
4. Execute o diagnóstico:
   `python .\diagnostics\check_ui.py`
5. Inicie a interface:
   `streamlit run dashboard.py`

Leia `README-PLATAFORMA-ANALITICA.md` para arquitetura, funções de cada arquivo, operação de cada tela e limitações.

**Atenção:** o DuckDB pode bloquear acesso entre o coletor CDC e o dashboard em processos diferentes. Nesta versão, valide a interface com `app.py` parado. Não apague o banco nem os checkpoints para contornar bloqueios.
