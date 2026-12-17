"""Doktorvater in the browser: a static page that runs the engine with Pyodide.

``bridge`` is the only module the page calls into; it speaks JSON and reads the
game only through the session's player view, like the terminal UI.
"""
