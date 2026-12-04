# The evaluation slice

A frozen copy of the 500-game demo slice and its reviews as they were at v1.1.0. The model-written
sentences (`whyfinder rag eval`, ADR-0009) and the retrieval labels (`whyfinder rag labels`, #33)
sample their picks from it, so their cached generations, judgments and the label sheet stay valid
while the site's slice grows (#98). Change it only together with a new `llm.yml` run and a new
label pool.
