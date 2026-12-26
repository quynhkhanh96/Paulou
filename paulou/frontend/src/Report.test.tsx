import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as api from "./api";
import { ATTEMPT, SENTENCE } from "./fixtures";
import { LearnerResults } from "./LearnerResults";
import { ReportLesson } from "./Report";

vi.mock("./api", async (original) => ({ ...(await original<typeof api>()), sendReport: vi.fn() }));
const sendReport = vi.mocked(api.sendReport);
beforeEach(() => {
  sendReport.mockReset(); // braces: a returned mock would be called as a cleanup
});

const recording = new Blob(["voice"], { type: "audio/webm" });
const results = (reporting: { typedText: string; tab: string } | null) =>
  render(<LearnerResults attempt={ATTEMPT} sentence={SENTENCE} recording={recording} recordingUrl={null} reporting={reporting} />);

describe("report a result (D80)", () => {
  it("sends nothing until the learner has seen what is sent and pressed send", async () => {
    sendReport.mockResolvedValue();
    const user = userEvent.setup();
    results({ typedText: "Bonjour  les amis", tab: "1" });

    await user.click(screen.getByRole("button", { name: /don't agree/i }));
    expect(screen.getByText(/sends your recording/i)).toHaveTextContent(/6 months at most/i);
    expect(sendReport).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /send with my recording/i }));
    expect(await screen.findByText(/was sent/i)).toBeInTheDocument();
    expect(sendReport).toHaveBeenCalledWith(
      { kind: "result", typed_text: "Bonjour  les amis", sentence: SENTENCE, tab: "1", unit_id: "c1_unit_0", attempt: ATTEMPT },
      recording,
    );
  });

  it("remembers a sent report when the card is closed and opened again", async () => {
    sendReport.mockResolvedValue();
    const user = userEvent.setup();
    results({ typedText: "x", tab: "1" });
    await user.click(screen.getByRole("button", { name: /don't agree/i }));
    await user.click(screen.getByRole("button", { name: /send with/i }));
    await screen.findByText(/was sent/i);
    const chip = within(screen.getByRole("group", { name: "Words" })).getAllByRole("button")[0];
    await user.click(chip);
    await user.click(chip);
    expect(screen.getByText(/was sent/i)).toBeInTheDocument();
  });

  it("shows no button when reports are off", () => {
    results(null);
    expect(screen.queryByRole("button", { name: /don't agree/i })).not.toBeInTheDocument();
  });
});

describe("report a lesson (D80)", () => {
  const context = { typed_text: "Le 15/03/2026", sentence: SENTENCE, tab: "0", unit_id: null };

  it("takes several kinds of problem and sends no recording", async () => {
    sendReport.mockResolvedValue();
    const user = userEvent.setup();
    render(<ReportLesson context={context} />);
    await user.click(screen.getByRole("button", { name: /report a mistake/i }));
    const audio = screen.getByRole("button", { name: "Audio" });
    await user.click(screen.getByRole("button", { name: "Where it is split" }));
    await user.click(audio);
    await user.click(screen.getByRole("button", { name: "Pronunciation" }));
    await user.click(audio); // changed their mind
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(sendReport).toHaveBeenCalledWith({ ...context, kind: "lesson", issues: ["split", "pronunciation"] }));
    expect(await screen.findByText(/was sent/i)).toBeInTheDocument();
  });

  it("can be sent without choosing anything", async () => {
    sendReport.mockResolvedValue();
    const user = userEvent.setup();
    render(<ReportLesson context={context} />);
    await user.click(screen.getByRole("button", { name: /report a mistake/i }));
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(sendReport).toHaveBeenCalledWith({ ...context, kind: "lesson", issues: [] });
  });

  it("says so when sending fails, and keeps the choices", async () => {
    sendReport.mockRejectedValue(new api.ApiError(500, "report_failed", "The report could not be saved."));
    const user = userEvent.setup();
    render(<ReportLesson context={context} />);
    await user.click(screen.getByRole("button", { name: /report a mistake/i }));
    await user.click(screen.getByRole("button", { name: "Audio" }));
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be saved");
    expect(screen.getByRole("button", { name: "Audio" })).toHaveAttribute("aria-pressed", "true");
  });
});
