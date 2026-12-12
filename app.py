"""WSGI entry point for Karya. Run on port 5001 to coexist with other apps."""
from karyas import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)
