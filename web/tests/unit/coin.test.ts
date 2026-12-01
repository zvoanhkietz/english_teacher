import { describe, expect, it } from "vitest";
import { coinEl, coinText } from "../../src/ui/coin";

describe("credit shown as a coin", () => {
  it("turns every amount in credit into the number and a coin", () => {
    const p = coinEl("p", {}, "Quỹ còn 1 200 / 3 600 credit · ví −300 credit");
    const amounts = [...p.querySelectorAll(".coin-amount")];
    expect(amounts.map((a) => a.firstChild?.textContent)).toEqual(["3 600", "−300"]);
    expect(p.querySelectorAll(".coin svg")).toHaveLength(2);
    // screen readers (and copy-paste) still get the word
    expect(p.textContent).toBe("Quỹ còn 1 200 / 3 600 credit · ví −300 credit");
  });

  it("leaves the word alone when it is not an amount", () => {
    const nodes = coinText("Không đủ credit để đăng ký");
    expect(nodes).toHaveLength(1);
    expect(nodes[0]?.textContent).toBe("Không đủ credit để đăng ký");
    const rate = coinEl("span", {}, "≈ 20 000 000 đ · 1 credit = 1 000 đ");
    expect(rate.querySelectorAll(".coin")).toHaveLength(1);
  });
});
