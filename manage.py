"""Administrative commands for a configured SmartHire installation."""
from server import create_app
from transport import lifecycle


if __name__ == "__main__":
    app = create_app()
    with lifecycle():
        app.cli()
