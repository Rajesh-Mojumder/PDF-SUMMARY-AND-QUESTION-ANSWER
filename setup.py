from setuptools import setup, find_packages

setup(
    name="pdf-chatbot",
    version="1.0.0",
    author="Your Name",
    description="AI-powered PDF Q&A Chatbot with Flask backend",
    packages=find_packages(),
    install_requires=[
        "flask",
        "flask-cors",
        "transformers==4.44.2",
        "torch",
        "PyPDF2",
        "sentencepiece",
        "PyJWT",
        "werkzeug",
    ],
    python_requires=">=3.9",
)
