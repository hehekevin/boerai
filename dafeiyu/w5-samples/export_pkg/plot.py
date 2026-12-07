def make_figure():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    ax.plot([1,2,3],[2,3,1], "o-")
    ax.set_xlabel("Time (s)"); ax.set_ylabel("Signal")
    return fig
