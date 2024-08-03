# Currently deprecated, dependencies not packaged
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from typing import Dict
from sharedSummaryClasses import PoolSummary


def genUsageDonutCharts(outputDir: str, poolInfo: Dict[str, PoolSummary]):
    for summary in poolInfo.values():
        print("Generating status graphics")
        usageBreakdown = [summary.avail, summary.refer, summary.used - summary.refer]

        labels = ["Available\n" + convertDataQuantityToString(usageBreakdown[0]),
                  "Referenced\n" + convertDataQuantityToString(usageBreakdown[1]),
                  "Snapshots\n" + convertDataQuantityToString(usageBreakdown[2])]
        colors = ['#7edb6e', '#6eb5db', '#dbaa6e']
        
        if usageBreakdown[2] < 1000000:
            usageBreakdown = usageBreakdown[:-1]
            labels = labels[:-1]
            colors = colors[:-1]

        ax = plt.subplot()
        wedges, _ = plt.pie(usageBreakdown, colors=colors,
                                wedgeprops={"width": 0.4, "linewidth": 3, "edgecolor":"white"}) 

        bbox_props = dict(boxstyle="square,pad=0.3", fc="w", ec="k", lw=0.72)
        kw = dict(arrowprops=dict(arrowstyle="-"),
                bbox=bbox_props, zorder=0, va="center")
        finalWedge = list(wedges)[-1]
        prevAngle = (finalWedge.theta2 - finalWedge.theta1)/2. + finalWedge.theta1
        for i, p in enumerate(wedges):
            ang = (p.theta2 - p.theta1)/2. + p.theta1
            adjAng = ang if abs(ang - prevAngle) > 15 else prevAngle + 15
            prevAngle = adjAng
            x, y = np.cos(np.deg2rad(ang)), np.sin(np.deg2rad(ang))
            xAdj, yAdj = np.cos(np.deg2rad(adjAng)), np.sin(np.deg2rad(adjAng))
            connectionstyle = f"angle,angleA=0,angleB={adjAng + 3.5*(adjAng - ang)}"
            kw["arrowprops"].update({"connectionstyle": connectionstyle})
            ax.annotate(labels[i], xy=(x, y), xytext=(1.5*np.sign(xAdj), 1.6*yAdj),
                        horizontalalignment="center", **kw)

        ax.annotate(summary.name, xy=(0, 0), xytext=(0, -0.02),
                        horizontalalignment="center", fontsize=16)
        plt.tight_layout()
        # Setting transparent=true does not affect edge colors and inside textboxes
        # Must Manually map white to transparent
        plt.savefig(outputDir + "/usageGraph" + summary.name + ".png", format="png")
        plt.cla()
        mapImageColorToTransparent(outputDir + "/usageGraph" + summary.name + ".png", [255, 255, 255])

def convertDataQuantityToString(quantity: int) -> str:
    if quantity > 1000000000000:
        return "{:.1f}T".format(quantity / 1000000000000.0)
    if quantity > 1000000000:
        return "{:.1f}G".format(quantity / 1000000000.0)
    if quantity > 1000000:
        return "{:.1f}M".format(quantity / 1000000.0)
    if quantity > 1000:
        return "{:.1f}K".format(quantity / 1000.0)
    return str(quantity) + "B"

def mapImageColorToTransparent(imagePath, targetColor):
    image = np.asarray(Image.open(imagePath).convert("RGBA"))
    image[:, :, 3] = (255 * (image[:, :, :3] < 210).any(axis=2)).astype(np.uint8)
    image_transparent = Image.fromarray(image)
    image_transparent.save(imagePath, "PNG")
