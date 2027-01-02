# Third-party notices

The [MIT License](LICENSE) covers benchgap's code. It does not cover the data: each source's scores
remain under the source's own license, wherever they are kept (`data/baseline/`, the `data` branch,
`tests/data/seed.csv`, the website and its API).
[`src/benchgap/sources.json`](src/benchgap/sources.json) names, for every source, the license, the
credit it asks for and what benchgap changed; the site shows the same at
[benchgap.net/method#sources](https://benchgap.net/method#sources), and every score names its source.

BenchLM.ai's copy has scores that it took from others, such as Artificial Analysis. The boards that
Artificial Analysis ran are left out of `data/baseline/` and the `data` branch; the older sample in
`tests/data/seed.csv` still has some of them.

| Source | License |
| --- | --- |
| [BenchLM.ai](https://benchlm.ai/data), frozen on 31 December 2026 | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): no commercial use |
| [Epoch AI](https://epoch.ai/benchmarks) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Vals AI](https://www.vals.ai/benchmarks) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as each benchmark's page states |
| [Decision Index](https://huggingface.co/datasets/multimodalart/decision-index-leaderboard) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [OpenRouter](https://openrouter.ai/benchmarks/gpqa-diamond) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Terminal-Bench](https://github.com/harbor-framework/terminal-bench) | [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [SkillsBench](https://github.com/benchflow-ai/skillsbench) | [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [ParseBench](https://github.com/run-llama/ParseBench) | [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [Bug Hunt Bench](https://github.com/phuryn/bug-hunt-bench), Pawel Huryn | MIT |
| [NYT Connections benchmark](https://github.com/lechmazur/nyt-connections) | none stated: only model names and scores are taken |
| [DeepSWE](https://deepswe.datacurve.ai/) | none stated: only model names and scores are taken |
| [ExtractBench](https://github.com/run-llama/ExtractBench) | [Apache-2.0](https://github.com/run-llama/ExtractBench/blob/main/LICENSE) |
| [Flutter Bench](https://flutter.dev/flutterbench) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [ResearchClawBench](https://internscience.github.io/ResearchClawBench-Home/) | [MIT](https://github.com/InternScience/ResearchClawBench-Home/blob/HEAD/LICENSE) |
| [AutoRLBench](https://thinking-space.github.io/AutoRLBench/) | [Apache-2.0](https://github.com/Thinking-Space/AutoRLBench/blob/main/LICENSE) |
| [LiveBench](https://livebench.ai/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [JevBench](https://benchmarkheaven.com/jev-models) | [MIT](https://github.com/fstandhartinger/jevbench/blob/main/LICENSE) |
| [MMMU](https://mmmu-benchmark.github.io/#leaderboard) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [JobBench](https://job-bench.github.io/) | [Apache-2.0](https://github.com/Job-Bench/job-bench.github.io/blob/HEAD/LICENSE) |
| [ProgramBench](https://github.com/ProgramBench/submissions) | [MIT](https://github.com/ProgramBench/submissions/blob/main/LICENSE) |
| [MathArena](https://matharena.ai) | [CC BY-NC-SA 4.0 and CC BY-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [SEC-bench Pro](https://sec-bench.github.io/) | [Apache-2.0](https://github.com/SEC-bench/sec-bench.github.io/blob/HEAD/LICENSE) |
| [τ-bench](https://github.com/sierra-research/tau2-bench) | [MIT](https://github.com/sierra-research/tau2-bench/blob/main/LICENSE) |
| [models.dev](https://models.dev) | MIT, below |
| Model makers' repositories on [Hugging Face](https://huggingface.co) | Apache-2.0, MIT or CC BY 4.0, as each repository states |

## models.dev

MIT License

Copyright (c) 2025 models.dev

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
