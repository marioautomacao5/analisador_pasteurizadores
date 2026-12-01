
from database.sqlserver_reader import conectar_sqlserver


def testar():

    conexao = None

    try:
        conexao = conectar_sqlserver()
        cursor = conexao.cursor()

        cursor.execute("""
            SELECT
                DB_NAME() AS Banco,
                SUSER_SNAME() AS LoginSQL,
                USER_NAME() AS UsuarioBanco,
                HAS_PERMS_BY_NAME(
                    'dbo.PZ_PET',
                    'OBJECT',
                    'SELECT'
                ) AS PodeLer,
                HAS_PERMS_BY_NAME(
                    'dbo.PZ_PET',
                    'OBJECT',
                    'INSERT'
                ) AS PodeInserir;
        """)

        resultado = cursor.fetchone()

        print("\n=== TESTE DE CONEXÃO ===")
        print("Banco:", resultado.Banco)
        print("Login:", resultado.LoginSQL)
        print("Usuário:", resultado.UsuarioBanco)
        print("Pode ler:", resultado.PodeLer)
        print("Pode inserir:", resultado.PodeInserir)

        assert resultado.PodeLer == 1
        assert resultado.PodeInserir == 0

        print("\nCONEXÃO E PERMISSÕES VALIDADAS!")

    except Exception as erro:
        print("\nERRO NA CONEXÃO:")
        print(erro)

    finally:
        if conexao:
            conexao.close()


if __name__ == "__main__":
    testar()
