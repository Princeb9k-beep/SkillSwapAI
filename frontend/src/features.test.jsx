import { act, render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { featureForPath, useFeatures, __setDisabledForTests } from "./features.js";

function Probe({ path }) {
  const { pathEnabled } = useFeatures();
  return <span>{pathEnabled(path) ? "on" : "off"}</span>;
}

describe("feature switches", () => {
  it("maps routes (with sub-paths and queries) to their feature", () => {
    expect(featureForPath("/twin")).toBe("twin");
    expect(featureForPath("/community?id=3")).toBe("community");
    expect(featureForPath("/rooms/abc")).toBe("rooms");
    expect(featureForPath("/matches")).toBeNull();
    expect(featureForPath("/")).toBeNull();
  });

  it("hides held-back routes and keeps launch routes", () => {
    __setDisabledForTests(["twin"]);
    const { rerender } = render(<Probe path="/twin" />);
    expect(screen.getByText("off")).toBeInTheDocument();
    rerender(<Probe path="/matches" />);
    expect(screen.getByText("on")).toBeInTheDocument();
  });

  it("re-renders when a feature is released", () => {
    __setDisabledForTests(["twin"]);
    render(<Probe path="/twin" />);
    expect(screen.getByText("off")).toBeInTheDocument();
    act(() => __setDisabledForTests([]));
    expect(screen.getByText("on")).toBeInTheDocument();
  });
});
