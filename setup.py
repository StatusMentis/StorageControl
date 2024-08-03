from setuptools import setup, find_packages

setup(
    name='chronobrowser',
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
            'ChronoBrowserServe = StorageControl.wsgi:main',
            'ChronoBrowserUpdate = StorageControl.updateStatus:main'
        ],
    }
)