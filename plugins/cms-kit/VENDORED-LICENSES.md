# Vendored content licences

See the root `CREDITS.md` for which files use which source.

## cms-ml/marketplace (https://github.com/cms-ml/marketplace, commit 15e70ac)

```
MIT License

Copyright (c) 2026 cms-ml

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
```

## IRIS-HEP marketplace (https://github.com/iris-hep/marketplace)

`skills/cms-plotting/references/hist.md` and `skills/awkward/` derive, through cms-ml/marketplace's `hist`,
`awkward-array` and `vector-awkward` skills, from the IRIS-HEP marketplace skills of the same names (Gordon Watts, Ben
Galewsky; upstream commit ca69e49 as recorded by cms-ml). Changes: rewritten for these skills (awkward and vector
merged into one), gotchas re-checked with hist 2.12.1, mplhep 1.3.3, awkward 2.14.0 and vector 1.9.0.

```text
BSD 3-Clause License

Copyright (c) 2025, IRIS-HEP

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## CMS Open Data workshop 2022, CMSSW lesson (CC-BY 4.0)

Parts of `skills/cmssw-dev/references/` (topic structure, the EDAnalyzer example and the Open Data file) are derived,
through cms-ml/marketplace's `cmssw` skill, from work that is Copyright © The CMS Collaboration (<https://cms.cern/>):
the CMS Open Data workshop 2022 CMSSW lesson, <https://cms-opendata-workshop.github.io/workshop2022-lesson-cmssw/>,
licensed CC-BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Changes: rewritten, rebuilt and rerun on
CMSSW_15_0_22.
