"""seqtools module
   contains functions for cleaning and easy visualization of sequences"""
    

def clean(seq):
    """Returns a sequence (seq) without any space or end-of-line character"""
    return seq.strip().replace(' ', '').replace('\n', '').replace('\r', '')


def chunks(seq, size):
    """Returns a sequence (seq) formatted in chuncks of size (size) sepparated
       with end-of-line characters"""
    seq = str(seq)  # in case seq is a Biopython sequence
    seq_list = [seq[i:i+size] for i in range(0, len(seq), size)]
    return '\n'.join(seq_list)


def cutseq(seq):
    """Returns a sequence that is multiple of 3 by cutting the last bases.
       This is useful in translation"""
    rem = len(seq) % 3
    if rem != 0:
        return seq[:-rem]
    else:
        return seq


# This will only be executed when the file is executed as a script
# (python seqtools.py), not when it is imported by app.py
if __name__ == '__main__':
    seq = """ atg gga tag ccg
             atg cgt aaa c """
    print(clean(seq))
    print(chunks(clean(seq), 10))
    print(cutseq(clean(seq)))

  
