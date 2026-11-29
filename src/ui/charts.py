"""Matplotlib chart builders. Each function returns a figure; callers should close it."""
import matplotlib.pyplot as plt


def bar_chart(values: dict, title: str):
    fig, ax = plt.subplots(figsize=(7, 3.4))
    if values:
        labels, counts = list(values.keys()), list(values.values())
        ax.bar(labels, counts)
        ax.tick_params(axis="x", rotation=25)
    else:
        ax.text(.5, .5, "No data yet", ha="center", va="center")
        ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title); ax.set_ylabel("Emails")
    fig.tight_layout()
    return fig


def confidence_histogram(values):
    fig, ax = plt.subplots(figsize=(7, 3.4))
    if values:
        ax.hist(values, bins=[0, .5, .7, .9, 1.001], edgecolor="black")
    else:
        ax.text(.5, .5, "No confidence data yet", ha="center", va="center")
        ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("Confidence distribution"); ax.set_xlabel("Model confidence"); ax.set_ylabel("Emails")
    fig.tight_layout()
    return fig
