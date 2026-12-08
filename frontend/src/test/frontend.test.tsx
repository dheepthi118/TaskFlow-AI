import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { EmptyState, PriorityBadge, StatCard } from "../components/ui/Primitives";
import PixelComputer from "../components/PixelComputer";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";
import { fmtDate, isOverdue } from "../utils/format";
import LoginPage from "../pages/LoginPage";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

// Mock the api module so login does not hit the network.
vi.mock("../services/api", () => ({
  authApi: {
    login: vi.fn(),
    me: vi.fn(),
  },
}));

describe("UI primitives", () => {
  it("renders StatCard with label and value", () => {
    render(<StatCard label="Total tasks" value={42} />);
    expect(screen.getByText("Total tasks")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
  });

  it("renders EmptyState with title and description", () => {
    render(
      <EmptyState
        title="No tasks found"
        description="Create your first task."
      />,
    );
    expect(screen.getByText("No tasks found")).toBeInTheDocument();
    expect(screen.getByText("Create your first task.")).toBeInTheDocument();
  });

  it("renders priority badges", () => {
    const { container } = render(
      <div>
        <PriorityBadge priority="high" />
        <PriorityBadge priority="low" />
      </div>,
    );
    expect(container.textContent).toContain("high");
    expect(container.textContent).toContain("low");
  });
});

describe("Pixel computer", () => {
  it("shows its exact first-load greeting briefly and does not repeat it", () => {
    vi.useFakeTimers();
    render(<PixelComputer />);
    const bubble = screen.getByRole("status");
    const companion = bubble.parentElement;

    expect(bubble).toHaveTextContent("Hi! Have a nice day!");
    act(() => vi.advanceTimersByTime(2800));
    expect(bubble).toHaveAttribute("aria-hidden", "true");
    act(() => vi.advanceTimersByTime(8000));
    expect(bubble).toHaveAttribute("aria-hidden", "true");
    expect(companion).not.toHaveClass("pixel-companion--paused");
  });

  it("pauses on hover and chooses a different message on the next hover", () => {
    render(<PixelComputer />);
    const computer = screen.getByRole("button", {
      name: "TaskFlow Buddy. Hover or tap for encouragement.",
    });
    const bubble = screen.getByRole("status");
    const companion = bubble.parentElement;

    fireEvent.pointerEnter(computer, { pointerType: "mouse" });
    expect(companion).toHaveClass("pixel-companion--paused");
    expect(bubble).toHaveAttribute("aria-hidden", "false");
    const firstMessage = bubble.textContent;
    expect(firstMessage).not.toBe("Hi! Have a nice day!");

    fireEvent.pointerLeave(computer, { pointerType: "mouse" });
    expect(bubble).toHaveAttribute("aria-hidden", "true");
    expect(companion).not.toHaveClass("pixel-companion--paused");

    fireEvent.pointerEnter(computer, { pointerType: "mouse" });
    expect(bubble.textContent).not.toBe(firstMessage);
  });

  it("toggles on touch and dismisses when tapping outside", () => {
    vi.useFakeTimers();
    render(<PixelComputer />);
    const computer = screen.getByRole("button", {
      name: "TaskFlow Buddy. Hover or tap for encouragement.",
    });
    const bubble = screen.getByRole("status");
    const companion = bubble.parentElement;

    act(() => vi.advanceTimersByTime(2800));
    const tap = (target: HTMLElement) => {
      const event = new Event("pointerdown", { bubbles: true, cancelable: true });
      Object.defineProperty(event, "pointerType", { value: "touch" });
      fireEvent(target, event);
    };

    tap(computer);
    expect(bubble).toHaveAttribute("aria-hidden", "false");
    expect(companion).toHaveClass("pixel-companion--paused");

    tap(computer);
    expect(bubble).toHaveAttribute("aria-hidden", "true");
    expect(companion).not.toHaveClass("pixel-companion--paused");

    tap(computer);
    tap(document.body);
    expect(bubble).toHaveAttribute("aria-hidden", "true");
    expect(companion).not.toHaveClass("pixel-companion--paused");
  });

  it("turns around at each viewport edge", () => {
    render(<PixelComputer />);
    const bubble = screen.getByRole("status");
    const companion = bubble.parentElement;

    fireEvent.animationIteration(companion!);
    expect(companion).toHaveClass("pixel-companion--facing-left");
    fireEvent.animationIteration(companion!);
    expect(companion).not.toHaveClass("pixel-companion--facing-left");
  });
});

describe("Login workflow", () => {
  it("renders the login form with demo credentials prefilled", () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>
            <LoginPage />
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(screen.getByText("TaskFlow AI")).toBeInTheDocument();
    expect(
      (screen.getByLabelText(/email/i) as HTMLInputElement).value,
    ).toBe("demo@taskflow.ai");
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
    expect(screen.getByText("demo@taskflow.ai / Demo1234!")).toBeInTheDocument();
  });
});

describe("Date formatting utils", () => {
  it("formats ISO dates", () => {
    const result = fmtDate("2025-01-15T10:00:00Z");
    expect(result).toMatch(/15 Jan 2025|Jan 15, 2025/);
  });

  it("detects overdue deadlines", () => {
    expect(isOverdue("2000-01-01T00:00:00Z")).toBe(true);
    expect(isOverdue("2999-01-01T00:00:00Z")).toBe(false);
    expect(isOverdue(null)).toBe(false);
  });
});
