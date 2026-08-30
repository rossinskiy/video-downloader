from setuptools import setup

setup(
    name="dlme",
    version="1.0.0",
    py_modules=["dlme"],
    install_requires=[
        "click",
        "rich",
        "yt-dlp",
    ],
    entry_points={
        "console_scripts": [
            "dlme=dlme:cli",
        ],
    },
)
