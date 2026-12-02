import { describe, expect, it } from "vitest";
import { LoopMeter, WorkMeter } from "../../src/perf/load-meter";

describe("WorkMeter", () => {
  it("tells how often the work ran, its average and its worst time, then starts again", () => {
    const meter = new WorkMeter();
    meter.add(40);
    meter.add(60);
    meter.add(230.4);
    expect(meter.take()).toBe("3x110/230");
    expect(meter.take()).toBe("0x0/0");
  });
});

describe("LoopMeter", () => {
  it("is not late when the timer fires every second", () => {
    const meter = new LoopMeter(false);
    meter.tick(0);
    meter.tick(1000);
    meter.tick(2001);
    expect(meter.take()).toBe("late=1 long=0/0");
  });

  it("tells the worst delay of the timer, and starts again after each look", () => {
    const meter = new LoopMeter(false);
    meter.tick(0);
    meter.tick(1300);
    meter.tick(7700); // the page was held up for more than five seconds
    meter.tick(8700);
    expect(meter.take()).toBe("late=5400 long=0/0");
    meter.tick(9700);
    expect(meter.take()).toBe("late=0 long=0/0");
  });

  it("adds up the long tasks the browser reports", () => {
    const meter = new LoopMeter(false);
    meter.longTask(120);
    meter.longTask(2400.6);
    expect(meter.take()).toBe("late=0 long=2521/2401");
  });

  it("forgets a pause made on purpose", () => {
    const meter = new LoopMeter(false);
    meter.tick(0);
    meter.restart();
    meter.tick(60_000);
    meter.tick(61_000);
    expect(meter.take()).toBe("late=0 long=0/0");
  });
});
