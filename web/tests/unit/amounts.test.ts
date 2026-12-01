import { describe, expect, it } from "vitest";
import { amountEl, amountText } from "../../src/ui/amounts";

describe("amounts shown with their icon", () => {
  it("turns every amount in credit into the number and a coin", () => {
    const p = amountEl("p", {}, "Quỹ còn 1 200 / 3 600 credit · ví −300 credit");
    const amounts = [...p.querySelectorAll(".coin-amount")];
    expect(amounts.map((a) => a.firstChild?.textContent)).toEqual(["3 600", "−300"]);
    expect(p.querySelectorAll(".coin svg")).toHaveLength(2);
    // screen readers (and copy-paste) still get the word
    expect(p.textContent).toBe("Quỹ còn 1 200 / 3 600 credit · ví −300 credit");
  });

  it("leaves the word alone when it is not an amount", () => {
    const nodes = amountText("Không đủ credit để đăng ký");
    expect(nodes).toHaveLength(1);
    expect(nodes[0]?.textContent).toBe("Không đủ credit để đăng ký");
    const rate = amountEl("span", {}, "≈ 20 000 000 đ · 1 credit = 1 000 đ");
    expect(rate.querySelectorAll(".coin")).toHaveLength(1);
  });

  it("shows XP as an experience potion, next to credit's coin", () => {
    const p = amountEl("p", {}, "Đạt: +400 XP vào thanh mới · 3200/6600 XP · phí 10 credit");
    expect(p.querySelectorAll(".xp-potion")).toHaveLength(2);
    expect(p.querySelectorAll(".coin")).toHaveLength(1);
    expect([...p.querySelectorAll(".coin-amount")].map((a) => a.firstChild?.textContent)).toEqual([
      "+400",
      "6600",
      "10",
    ]);
    expect(p.textContent).toBe("Đạt: +400 XP vào thanh mới · 3200/6600 XP · phí 10 credit");
    // "XP" without a number is a word, not an amount
    expect(amountEl("p", {}, "XP là điểm nỗ lực").querySelector(".xp-potion")).toBeNull();
  });
});
