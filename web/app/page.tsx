import katex from "katex";
import Workbench from "@/components/Workbench";

function Tex({ children, display = false }: { children: string; display?: boolean }) {
  const html = katex.renderToString(children, { displayMode: display, throwOnError: true, output: "html" });
  return display ? <div className="eq-block" dangerouslySetInnerHTML={{ __html: html }} /> : <span dangerouslySetInnerHTML={{ __html: html }} />;
}

const steps: [string, string][] = [
  ["Satellites transmit", "Each satellite broadcasts a ranging signal stamped with its own (corrected) clock and its orbit data."],
  ["The UAV receives", "The receiver measures arrival times against its own clock, giving one pseudorange per satellite."],
  ["Difference against a reference", "Subtracting the reference satellite\u2019s pseudorange removes the common receiver clock bias."],
  ["Solve for position", "Gauss\u2013Newton nonlinear least squares finds the point that best fits all range differences."],
];

export default function Page() {
  return (
    <main className="mx-auto max-w-[1320px] px-5 pb-16 pt-10 sm:px-8">
      <header className="max-w-[1000px]">
        <p className="text-[15px] text-ink-2">Interactive simulation for the Analog Communications course report</p>
        <h1 className="mt-2 text-[34px] font-semibold leading-[1.08] tracking-[-0.01em] sm:text-[46px]">
          UAV Localization Using Time Difference of Arrival (TDOA) from Satellite Signals
        </h1>
        <div className="prose-serif mt-4">
          <p>
            Navigation satellites transmit and the UAV only listens. Every received signal yields a pseudorange that contains the same unknown
            receiver-clock offset. Subtracting the pseudorange of a reference satellite removes that offset; each remaining range difference
            places the UAV on one sheet of a hyperboloid, and nonlinear least squares finds the point where the sheets meet.
          </p>
        </div>
      </header>

      <ol className="mt-8 grid border-y border-ink sm:grid-cols-2 lg:grid-cols-4" aria-label="Signal and processing path">
        {steps.map(([t, d], i) => (
          <li key={t} className="border-rule py-4 pr-5 lg:pl-5 lg:first:pl-0 lg:[&:not(:first-child)]:border-l">
            <div className="flex items-baseline gap-2">
              <span className="text-[15px] font-semibold text-air">{i + 1}</span>
              <span className="text-[17px] font-semibold">{t}</span>
            </div>
            <p className="mt-1 text-[14px] leading-snug text-ink-2">{d}</p>
          </li>
        ))}
      </ol>

      <div className="mt-8">
        <Workbench />
      </div>

      <section id="model" className="mt-4 border-t border-ink pt-5" aria-labelledby="model-h">
        <h2 id="model-h" className="text-[24px] font-semibold leading-tight">The model behind the simulation</h2>
        <div className="mt-5 grid gap-x-12 gap-y-8 lg:grid-cols-2">
          <div className="prose-serif">
            <h3 className="font-sans text-[18px] font-semibold">Pseudoranges, not TDOA, are what a GNSS receiver measures</h3>
            <p>
              GPS and Galileo receivers measure the time of arrival of each signal against their own clock. Multiplying the apparent travel time
              by <Tex>c</Tex> gives a pseudorange, a geometric range corrupted by the receiver clock bias <Tex>{"\\delta t_r"}</Tex>:
            </p>
            <Tex display>{"\\rho_i = \\lVert \\mathbf r - \\mathbf s_i \\rVert + c\\,\\delta t_r + \\varepsilon_i, \\qquad i = 1,\\dots,N"}</Tex>
            <p>
              Here <Tex>{"\\mathbf r"}</Tex> is the UAV position and <Tex>{"\\mathbf s_i"}</Tex> the satellite position, both in metres in the
              Earth-centred, Earth-fixed (ECEF) frame; <Tex>{"\\varepsilon_i"}</Tex> is measurement noise in metres. A conventional receiver
              estimates <Tex>{"\\delta t_r"}</Tex> as a fourth unknown. The TDOA formulation used here is the equivalent alternative: it forms
              differences of those pseudoranges.
            </p>
            <h3 className="mt-6 font-sans text-[18px] font-semibold">Differencing against a reference satellite</h3>
            <p>Taking satellite 1 as the reference, with arrival times <Tex>{"t_i"}</Tex> on the receiver clock,</p>
            <Tex display>{"\\Delta t_{i1} = t_i - t_1, \\qquad c\\,\\Delta t_{i1} = \\lVert \\mathbf r - \\mathbf s_i \\rVert - \\lVert \\mathbf r - \\mathbf s_1 \\rVert + (\\varepsilon_i - \\varepsilon_1)"}</Tex>
            <p>
              The term <Tex>{"c\\,\\delta t_r"}</Tex> appears in both pseudoranges and cancels exactly. The price is that the reference noise
              appears in every difference, so the <Tex>{"N-1"}</Tex> differences are correlated with covariance
            </p>
            <Tex display>{"\\boldsymbol\\Sigma = \\sigma^2 \\left(\\mathbf I + \\mathbf 1 \\mathbf 1^{\\mathsf T}\\right), \\qquad \\mathbf W = \\boldsymbol\\Sigma^{-1}"}</Tex>
            <h3 className="mt-6 font-sans text-[18px] font-semibold">Hyperbolic geometry</h3>
            <p>
              A constant range difference to two satellites defines one sheet of a hyperboloid of revolution whose foci are the two satellites.
              Each extra satellite adds a sheet; the UAV lies where they all intersect. Three unknowns need at least three independent
              differences, so at least four satellites. Four is the minimum, not a guarantee: with exactly four the sheets can intersect twice
              and the fix has no redundancy, and nearly coplanar or clustered satellites give a poorly conditioned, noise-sensitive solution.
            </p>
          </div>
          <div className="prose-serif">
            <h3 className="font-sans text-[18px] font-semibold">Nonlinear least squares</h3>
            <p>
              The model <Tex>{"f_i(\\mathbf r) = \\lVert \\mathbf r - \\mathbf s_i \\rVert - \\lVert \\mathbf r - \\mathbf s_1 \\rVert"}</Tex> is
              linearised about the current estimate. Row <Tex>i</Tex> of the Jacobian is the difference of two unit line-of-sight vectors,
            </p>
            <Tex display>{"\\mathbf h_i^{\\mathsf T} = \\frac{(\\mathbf r - \\mathbf s_i)^{\\mathsf T}}{\\lVert \\mathbf r - \\mathbf s_i \\rVert} - \\frac{(\\mathbf r - \\mathbf s_1)^{\\mathsf T}}{\\lVert \\mathbf r - \\mathbf s_1 \\rVert}"}</Tex>
            <p>and each Gauss&ndash;Newton step solves the weighted normal equations</p>
            <Tex display>{"\\Delta \\mathbf r = \\left(\\mathbf H^{\\mathsf T} \\mathbf W \\mathbf H\\right)^{-1} \\mathbf H^{\\mathsf T} \\mathbf W \\left[\\mathbf d - \\mathbf f(\\mathbf r)\\right], \\qquad \\mathbf r \\leftarrow \\mathbf r + \\Delta \\mathbf r"}</Tex>
            <p>
              Iteration starts at the Earth&rsquo;s centre and stops when the step is below 1&nbsp;µm. The geometry enters through the dilution of
              precision, the factor that turns σ into position error:
            </p>
            <Tex display>{"\\mathrm{PDOP} = \\sqrt{\\operatorname{tr}\\left(\\mathbf H^{\\mathsf T} (\\mathbf I + \\mathbf 1\\mathbf 1^{\\mathsf T})^{-1} \\mathbf H\\right)^{-1}}, \\qquad \\mathrm{RMSE}_{3\\mathrm D} \\approx \\sigma \\cdot \\mathrm{PDOP}"}</Tex>
            <p>
              With the weight <Tex>{"\\mathbf W"}</Tex> the TDOA solution is identical to the four-state pseudorange solution and does not depend
              on which satellite is the reference. Without it, the reference choice changes the accuracy; switch to unweighted to see this.
            </p>
            <h3 className="mt-6 font-sans text-[18px] font-semibold">Assumptions and limits of this demonstration</h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-5">
              <li>Satellite positions are known exactly and satellite clocks are corrected to system time; orbit and clock errors are injected only in the report&rsquo;s error-source experiment.</li>
              <li>Satellites follow idealised circular Walker orbits (GPS-like 24/6/1 at 26&nbsp;560&nbsp;km, Galileo-like 24/3/1 at 29&nbsp;600&nbsp;km); real almanacs differ.</li>
              <li>One common epoch: satellite motion during signal transit, Earth rotation during transit (Sagnac) and relativistic terms are neglected.</li>
              <li>Propagation is a straight line. Ionosphere, multipath and receiver noise are lumped into σ; only the troposphere can be switched on as a separate, non-cancelling bias.</li>
              <li>The receiver clock bias is constant over the epoch; signal acquisition, tracking and the navigation message are not simulated.</li>
            </ul>
            <p className="mt-3">
              This is a teaching model of the positioning geometry and the estimator. It is not an operational GNSS receiver.
            </p>
          </div>
        </div>
      </section>

      <footer className="mt-12 border-t border-rule pt-5 text-[14px] leading-relaxed text-ink-2">
        <p>
          Prepared by Muamel Tahsin Ali and Ghasaq Firas Nooruldeen, Stage 3, Department of Space Technology Engineering, Electrical Engineering
          Technical College, Middle Technical University, Baghdad. Course: Analog Communications, December 2026.
        </p>
        <p className="mt-1">
          The browser computations use the same constants, constellation, elevation mask, scenario and solver as the Python simulation in the report.
          Random draws use a different generator, so individual noisy fixes differ while the statistics agree.
        </p>
      </footer>
    </main>
  );
}
