"""Create a comparison file from the original wide scan without modifying it."""

import csv
from motras_experiment_gui.sweep import DATA, axis


def export():
    dest = DATA / "reference_comparison" / "wide_provisional.csv"
    with (
        (DATA / "20261227_133933" / "spectrum.csv").open() as src,
        dest.open("w", newline="") as out,
    ):
        writer = csv.writer(out)
        writer.writerow(
            [
                "motor_step",
                "raw_energy",
                "elapsed_s",
                "nominal_nm",
                "d2_estimate_nm",
                "BaSO4_fit_nm",
                "extrapolated",
                "verified",
            ]
        )
        for row in csv.DictReader(src):
            step = int(row["motor_position"])
            d = axis(step, "d2")
            writer.writerow(
                [
                    step,
                    row["raw_energy"],
                    row["elapsed_s"],
                    step / 10,
                    d["x"],
                    axis(step, "reference")["x"],
                    d["extrapolated"],
                    False,
                ]
            )
    return dest


if __name__ == "__main__":
    print(export())
