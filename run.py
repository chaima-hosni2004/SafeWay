
import threading
import webbrowser
import uvicorn

def open_browser():
    webbrowser.open_new_tab("http://127.0.0.1:8000/")
    webbrowser.open_new_tab("http://127.0.0.1:8000/supervision")
    webbrowser.open_new_tab("http://127.0.0.1:8000/simulator")

if __name__ == "__main__":
    threading.Timer(2, open_browser).start()

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )
