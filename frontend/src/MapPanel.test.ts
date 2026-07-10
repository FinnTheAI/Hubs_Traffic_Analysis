import { expect, test } from "vitest";

import { constrainBoundsToAspect } from "./MapPanel";

test("drawn bounds expand to the selected fixed aspect ratio", () => {
  const corrected = constrainBoundsToAspect(
    { west: 113.26, south: 22.98, east: 113.28, north: 23.0 },
    "16:9"
  );

  const longitudeSpan = corrected.east - corrected.west;
  const latitudeSpan = corrected.north - corrected.south;
  const projectedRatio = longitudeSpan * Math.cos(23 * Math.PI / 180) / latitudeSpan;
  expect(projectedRatio).toBeCloseTo(16 / 9, 3);
  expect(corrected.west).toBeLessThanOrEqual(113.26);
  expect(corrected.east).toBeGreaterThanOrEqual(113.28);
  expect(corrected.south).toBeLessThanOrEqual(22.98);
  expect(corrected.north).toBeGreaterThanOrEqual(23.0);
});
