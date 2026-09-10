@app.route("/transform_input.html")
def transform_input():
    return render_template("transform_input.html")


@app.route("/transform_results.html", methods=["POST"])
def transform_results():
    input_seq = seqtools.clean(request.form["input_seq"])
    transform = request.form["transform"]
    input_seq = Seq(input_seq)
    if transform == "translate":
        output_seq = seqtools.cutseq(input_seq).translate()
    elif transform == "transcribe":
        output_seq = input_seq.transcribe()
    output_text = seqtools.chunks(output_seq, 120)
    input_text = seqtools.chunks(input_seq, 120)
    return render_template("transform_results.html", **locals())

