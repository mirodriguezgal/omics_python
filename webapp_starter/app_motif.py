@app.route("/motif_input.html")
def motif_input():
    return render_template("motif_input.html")


@app.route("/motif_results.html", methods=["POST"])
def motif_results():
    input_seq = seqtools.clean(request.form["input_seq"])
    motif_seq = seqtools.clean(request.form["motif_seq"])
    input_text = seqtools.chunks(input_seq, 120)
    motif_text = seqtools.chunks(motif_seq, 120)
    if motif_seq in input_seq:
        out_text = "The sequence DOES contain the motif"
    else:
        out_text = "The sequence does NOT contain the motif"
    return render_template("motif_results.html", **locals())
