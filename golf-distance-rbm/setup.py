"""Setup script for golf-distance-rbm package."""

from setuptools import setup, find_packages
from pathlib import Path

here = Path(__file__).parent
long_description = (here / "README.md").read_text(encoding="utf-8")

setup(
    name="golf-distance-rbm",
    version="0.1.0",
    description=(
        "Measure distance to the golf flag using Ray-Ban Meta smart glasses "
        "and AI depth estimation."
    ),
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Thomas Cheng",
    license="MIT",
    python_requires=">=3.8",
    packages=find_packages(exclude=["tests", "tests.*"]),
    include_package_data=True,
    install_requires=[
        "numpy>=1.24.0",
        "opencv-python>=4.8.0",
        "Pillow>=10.0.0",
        "torch>=2.1.0",
        "torchvision>=0.16.0",
        "timm>=0.9.0",
    ],
    extras_require={
        "voice": ["pyttsx3>=2.90"],
        "viz": ["matplotlib>=3.7.0"],
        "server": ["fastapi>=0.104.0", "uvicorn[standard]>=0.24.0", "python-multipart>=0.0.6"],
        "yolo": ["ultralytics>=8.0.0"],
        "all": [
            "pyttsx3>=2.90",
            "matplotlib>=3.7.0",
            "fastapi>=0.104.0",
            "uvicorn[standard]>=0.24.0",
            "python-multipart>=0.0.6",
            "ultralytics>=8.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "golf-distance=golf_distance_rbm.main:main",
            "golf-distance-server=golf_distance_rbm.server:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Topic :: Scientific/Engineering :: Image Recognition",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    keywords="golf distance ray-ban meta smart-glasses depth-estimation",
    project_urls={
        "MetaDepth v2 Access": "https://forms.gle/xZdRRarTxi23Kaqc8",
    },
)
