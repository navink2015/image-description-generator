FROM python:3.10.9
# Or any preferred Python version.
COPY . /
RUN chmod +x image_desc.py
RUN pip install -r requirements.txt
CMD ["/bin/bash", "-c", "python image_desc.py"]
