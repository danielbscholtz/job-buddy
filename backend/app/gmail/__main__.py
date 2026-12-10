"""uv run python -m app.gmail login | logout | status"""

import sys
from pathlib import Path

from app.config import settings
from app.gmail import client


def main(command: str) -> int:
    if command == "login":
        secrets = Path(settings.gmail_client_secrets)
        if not secrets.exists():
            print(f"Arquivo {secrets} não encontrado. Veja o README, seção Gmail.")
            return 1
        client.login(secrets)
        print("Gmail conectado. O token ficou no cofre do sistema (keyring).")
        return 0
    if command == "logout":
        client.delete_token()
        print(
            "Token do Gmail apagado do cofre. Revogue também em myaccount.google.com/permissions."
        )
        return 0
    if command == "status":
        print("conectado" if client.is_connected() else "não conectado")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
