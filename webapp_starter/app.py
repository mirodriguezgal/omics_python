from flask import Flask, render_template, request
from Bio.Seq import Seq
import seqtools

#################################################################
#
# This is my fantastic Bioinformatics Web Application
#
#################################################################


# My app
app = Flask(__name__)


@app.route("/")
def main():
    return render_template("index.html")


# --- Paste the routes from app_motif.py here ------------------
# --- Paste the routes from app_transform.py here ---------------
# --- Add your own extra route(s) here (Part 3 of the tutorial) -


# Start the app (keep debug=True while building it).
# The guard below means "only run the dev server when this file is executed
# directly (python app.py)". Without it, importing app.py for testing -- which
# is exactly what check_webapp.py does -- would immediately try to launch a
# server and hang.
if __name__ == "__main__":
    app.run(debug=True)
