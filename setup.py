from setuptools import setup, find_packages

setup(
    name='storagecontrol',
    version='0.1',
    packages=find_packages("./.."),
    install_requires=[
        'flask.3.0.3',
        'gunicorn.22.0.0',
        'python-dateutil.2.9.0.post0',
        'pycryptodome.3.20.0'
    ],
    entry_points={
        'console_scripts': [
            'StorageControlServe = StorageControl.wsgi:main',
            'StorageControlUpdate = StorageControl.updateStatus:main'
        ],
    }
)