import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Modal, TableScroll } from "./components";
afterEach(cleanup);
it("keeps the header outside the keyboard-accessible scrolling region", () => {
  render(
    <Modal
      title="Rapor kanıtı"
      description="WO-001 · CNC-014"
      size="wide"
      close={vi.fn()}
    >
      <div className="modal-body">
        <p>Tam kaynak kanıtı</p>
        <button>Son işlem</button>
      </div>
    </Modal>,
  );
  const region = screen.getByRole("region", {
    name: "Rapor kanıtı içeriği",
  });
  expect(region).toHaveAttribute("tabindex", "0");
  expect(region).toHaveTextContent("Tam kaynak kanıtı");
  expect(region).not.toContainElement(
    screen.getByRole("button", { name: "Pencereyi kapat" }),
  );
  expect(screen.getByRole("dialog")).toHaveTextContent("WO-001 · CNC-014");
});
it("preserves focus containment, Escape dismissal and previous focus restoration", async () => {
  const trigger = document.createElement("button");
  trigger.textContent = "Kanıtı aç";
  document.body.append(trigger);
  trigger.focus();
  const close = vi.fn(),
    user = userEvent.setup();
  const { unmount } = render(
    <Modal title="Servis ziyareti" close={close}>
      <div className="modal-body">
        <input aria-label="Notlar" />
        <button>Raporu gönder</button>
      </div>
    </Modal>,
  );
  expect(screen.getByRole("button", { name: "Pencereyi kapat" })).toHaveFocus();
  await user.tab({ shift: true });
  expect(screen.getByRole("button", { name: "Raporu gönder" })).toHaveFocus();
  await user.tab();
  expect(screen.getByRole("button", { name: "Pencereyi kapat" })).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(close).toHaveBeenCalledTimes(1);
  unmount();
  expect(trigger).toHaveFocus();
  trigger.remove();
});

it("offers a keyboard scroll region and hint only for overflowing tables", () => {
  const { unmount } = render(<TableScroll label="Servis talebi listesi"><table><tbody><tr><td>Uzun Türkçe başlık</td></tr></tbody></table></TableScroll>);
  const region = screen.getByRole('region', { name: 'Servis talebi listesi' });
  expect(region).not.toHaveAttribute('tabindex');
  Object.defineProperties(region, { clientWidth: { value: 200, configurable: true }, scrollWidth: { value: 600, configurable: true } });
  fireEvent(window, new Event('resize'));
  expect(region).toHaveAttribute('tabindex', '0');
  expect(region).toHaveAccessibleDescription('Tablonun tamamını görmek için kaydırın.');
  Object.defineProperty(region, 'scrollWidth', { value: 200 });
  fireEvent(window, new Event('resize'));
  expect(region).not.toHaveAttribute('tabindex');
  expect(screen.queryByText('Tablonun tamamını görmek için kaydırın.')).not.toBeInTheDocument();
  Object.defineProperties(region, { clientHeight: { value: 100 }, scrollHeight: { value: 300 } });
  fireEvent(window, new Event('resize'));
  expect(region).toHaveAttribute('tabindex', '0');
  expect(region).toHaveAccessibleDescription('Tablonun tamamını görmek için kaydırın.');
  unmount();
});
