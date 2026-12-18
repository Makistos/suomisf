from app import app
from app.impl_kirjasampo_check import start_watcher

# Only gunicorn loads this module (once per worker, as it runs without
# --preload), so scripts and tests importing the app start no threads.
start_watcher()

if __name__ == '__main__':
    app.run()
