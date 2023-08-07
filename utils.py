import base64
from operator import itemgetter
import pandas as pd
from typing import Dict, List

import plotly.graph_objects as pgo

from genesis_models import GenesisItemState

state_to_marker_color: Dict[str, str] = {
    GenesisItemState.NORMAL: "green",
    GenesisItemState.OUT_OF_RANGE: "red",
    GenesisItemState.INACTIVE: "gray",
}


def sensor_data_to_df(self, dataset: List[Dict]) -> pd.DataFrame:
    df = pd.DataFrame(dataset)
    # df.to_csv("/var/cache/abot/temp.csv")
    if not df.empty:
        df["x"] = pd.to_datetime(df["x"], format="mixed").dt.tz_convert(
            tz="Asia/Kolkata"
        )
    return df


def convert_genesis_sensor_data_to_plotly(sensor_data: dict) -> pgo.Figure:
    data, metric_name, measure_unit, control_limits, threshold = itemgetter(
        "dataset", "metric_name", "measure_unit", "control_limits", "threshold"
    )(sensor_data)

    MTR_LTL = None
    MTR_UTL = None

    df = sensor_data_to_df(data)

    df["lcl"] = control_limits.get("LCL")
    df["ucl"] = control_limits.get("UCL")

    if threshold is not None:
        if threshold["lower"] is not None:
            MTR_LTL = float(threshold["lower"])
            df["lth"] = MTR_LTL
        if threshold["upper"] is not None:
            MTR_UTL = float(threshold["upper"])
            df["uth"] = MTR_UTL

    _custom_data = pd.concat(
        [df["state"].str.title(), df["minmax"].apply(pd.Series)], axis=1
    )

    df["is_outlier"] = (df["y"] < df["lcl"]) | (df["y"] > df["ucl"])

    df_outliers = df[df["is_outlier"]]

    fig = pgo.Figure()

    fig.add_trace(
        pgo.Scatter(
            x=df["x"],
            y=df["y"],
            customdata=_custom_data,
            mode="lines+markers",
            line_shape="spline",
            line={"color": "black"},
            name=metric_name,
            marker=dict(
                symbol="circle",
                size=8,
                color=df["state"]
                .map(lambda s: s.upper())
                .map(state_to_marker_color),
                opacity=0.9,
            ),
            hovertemplate=f"%{{y}} {measure_unit[0]} (%{{customdata[0]}})<br>Low: %{{customdata[1]:.2f}}  High: %{{customdata[2]:.2f}}<br><extra></extra>",
        )
    )

    if not df_outliers.empty:
        fig.add_trace(
            pgo.Scatter(
                x=df_outliers["x"],
                y=df_outliers["y"],
                mode="markers",
                name="Outlier",
            )
        )

    fig.update_layout(
        xaxis_title="Time",
        yaxis_title="%s (%s)" % tuple(measure_unit[::-1]),
        title="%s for %s" % (measure_unit[-1], metric_name),
        hovermode="x unified",
    )

    """ Threshold lines """

    # UCL
    fig.add_trace(
        pgo.Scatter(
            x=df["x"],
            y=df["ucl"],
            name="UCL",
            line_width=1,
            line_color="blue",
            line_dash="dashdot",
            mode="lines",
        )
    )

    # LCL
    fig.add_trace(
        pgo.Scatter(
            x=df["x"],
            y=df["lcl"],
            name="LCL",
            line_width=1,
            line_color="blue",
            line_dash="dashdot",
            mode="lines",
        )
    )

    if MTR_UTL is not None:
        # UTL
        fig.add_trace(
            pgo.Scatter(
                x=df["x"],
                y=df["uth"],
                name="Upper Limit",
                line_width=1,
                line_color="red",
                mode="lines",
            )
        )

    if MTR_LTL is not None:
        # LTL
        fig.add_trace(
            pgo.Scatter(
                x=df["x"],
                y=df["lth"],
                name="Lower Limit",
                line_width=1,
                line_color="red",
                mode="lines",
            )
        )

    return fig


def generate_plotly_preview_image(fig: pgo.Figure) -> str:
    img = fig.to_image(format="svg", width=640, height=360)
    return encode_image_uri(img, format="image/svg+xml")


def encode_image_uri(data: bytes, format="image/png") -> str:
    img_base64 = base64.b64encode(data).decode()
    return "data:%s;base64,%s" % (format, img_base64)
