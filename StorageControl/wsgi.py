from server import app
import subprocess, logging

def main():
    gunicorn_error_logger = logging.getLogger('gunicorn.error')
    app.logger.handlers.extend(gunicorn_error_logger.handlers)
    subprocess.run(['gunicorn', '-w', '1', '-b', '0.0.0.0', "StorageControl.server:app"])

if __name__ == '__main__':
    main()