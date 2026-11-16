import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Vitest runs with globals disabled, so Testing Library's automatic cleanup is not registered.
// Without this, rendered DOM leaks between tests.
afterEach(() => {
  cleanup();
});
