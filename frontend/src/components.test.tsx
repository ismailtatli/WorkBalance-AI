import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Modal } from "./components";
afterEach(cleanup);
it("keeps the header outside the keyboard-accessible scrolling region", () => {
  render(
    <Modal
      title="Report evidence"
      description="WO-001 · CNC-014"
      size="wide"
      close={vi.fn()}
    >
      <div className="modal-body">
        <p>Complete source evidence</p>
        <button>Last action</button>
      </div>
    </Modal>,
  );
  const region = screen.getByRole("region", {
    name: "Report evidence content",
  });
  expect(region).toHaveAttribute("tabindex", "0");
  expect(region).toHaveTextContent("Complete source evidence");
  expect(region).not.toContainElement(
    screen.getByRole("button", { name: "Close dialog" }),
  );
  expect(screen.getByRole("dialog")).toHaveTextContent("WO-001 · CNC-014");
});
it("preserves focus containment, Escape dismissal and previous focus restoration", async () => {
  const trigger = document.createElement("button");
  trigger.textContent = "Open evidence";
  document.body.append(trigger);
  trigger.focus();
  const close = vi.fn(),
    user = userEvent.setup();
  const { unmount } = render(
    <Modal title="Service visit" close={close}>
      <div className="modal-body">
        <input aria-label="Notes" />
        <button>Submit report</button>
      </div>
    </Modal>,
  );
  expect(screen.getByRole("button", { name: "Close dialog" })).toHaveFocus();
  await user.tab({ shift: true });
  expect(screen.getByRole("button", { name: "Submit report" })).toHaveFocus();
  await user.tab();
  expect(screen.getByRole("button", { name: "Close dialog" })).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(close).toHaveBeenCalledTimes(1);
  unmount();
  expect(trigger).toHaveFocus();
  trigger.remove();
});
