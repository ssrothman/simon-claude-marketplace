# EDM files, configurations and modules

Read when inspecting an EDM file, writing a first module or configuration, or when a module builds but produces
nothing.

Adapted from cms-ml/marketplace `cmssw` (MIT; parts from the CMS Open Data workshop CMSSW lesson, CC-BY 4.0). The
walkthrough below was built and run on CMSSW_15_0_22 (el9_amd64_gcc12) on 2026-12-08 against the 2015 Open Data
MiniAOD file named in section 4: 2000 events, 113 muons with pT > 10 GeV, as cms-ml reported on CMSSW_15_0_21.

## Contents
1. Inspecting EDM files
2. Concepts
3. A module and its configuration
4. Build and run
5. Adapting it

## 1. Inspecting EDM files
| Question | Command |
|---|---|
| Collections and labels in the file | `edmDumpEventContent <file>` (`--regex`, `--run`, `--lumi`) |
| Events, lumis, runs, size | `edmFileUtil <file>` (`-e` every run/lumi/event, `-j` JSON, `-a` adler32) |
| Which branches take the space | `edmEventSize -v <file> \| head` (sorted by compressed size) |
| Releases and configurations that produced it | `edmProvDump <file>` (grep a module label for its parameters) |
| Fully expanded configuration of my job | `edmConfigDump my_cfg.py` |

`edmDumpEventContent` columns are C++ type, module label, instance, process: they map to
`cms.InputTag("module", "instance", "process")` and to the type in `consumes<std::vector<pat::Jet>>(...)`. All tools
and `cmsRun` take `root://` URLs (`root://cmsxrootd.fnal.gov//store/...` US, `root://xrootd-cms.infn.it//store/...`
EU, `root://cms-xrd-global.cern.ch//store/...` global; a bare LFN works only at a CMS site).

## 2. Concepts
- A configuration builds one `cms.Process`; a `cms.Path` runs modules in order. Module types: `EDAnalyzer` (reads),
  `EDProducer` (adds products), `EDFilter` (can stop a Path), `Source`, `Service`. Products are labelled
  `module:instance:process` (`slimmedMuons::PAT`). `_cfg.py` is a top-level configuration, `_cfi.py` one module's
  defaults, `_cff.py` a reusable fragment. Units are GeV.
- Packages live at `src/<Subsystem>/<Package>/`; other depths break the build. `git cms-init` then `git cms-addpkg
  <Subsystem/Package>` (sparse checkout) or `git cms-merge-topic <user>:<branch>` need an empty `src/`: check out
  official packages before adding your own.
- `mkedanlzr`, `mkedprod`, `mkedfltr`, `mkesprod` write skeletons (`plugins/` and Catch2 tests in `test/`, no
  `_cfg.py`).

## 3. A module and its configuration
`plugins/BuildFile.xml` lists every package the code includes (a missing `<use>` shows as undefined symbols at link
time or a plugin load failure at run time):
```xml
<use name="FWCore/Framework"/>
<use name="FWCore/ParameterSet"/>
<use name="FWCore/PluginManager"/>
<use name="FWCore/ServiceRegistry"/>
<use name="CommonTools/UtilAlgos"/>
<use name="DataFormats/PatCandidates"/>
<use name="root"/>
<flags EDM_PLUGIN="1"/>
```
`plugins/DemoAnalyzer.cc`:
```cpp
#include "FWCore/Framework/interface/Frameworkfwd.h"
#include "FWCore/Framework/interface/one/EDAnalyzer.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/ParameterSet/interface/ConfigurationDescriptions.h"
#include "FWCore/ParameterSet/interface/ParameterSetDescription.h"
#include "FWCore/ServiceRegistry/interface/Service.h"
#include "CommonTools/UtilAlgos/interface/TFileService.h"
#include "DataFormats/PatCandidates/interface/Muon.h"
#include "TH1F.h"

class DemoAnalyzer : public edm::one::EDAnalyzer<edm::one::SharedResources> {
public:
  explicit DemoAnalyzer(const edm::ParameterSet&);
  static void fillDescriptions(edm::ConfigurationDescriptions& descriptions);

private:
  void analyze(const edm::Event&, const edm::EventSetup&) override;

  const edm::EDGetTokenT<pat::MuonCollection> muonToken_;
  const double minPt_;
  TH1F* hPt_;
};

DemoAnalyzer::DemoAnalyzer(const edm::ParameterSet& iConfig)
    : muonToken_(consumes<pat::MuonCollection>(iConfig.getParameter<edm::InputTag>("muons"))),
      minPt_(iConfig.getParameter<double>("minPt")) {
  usesResource(TFileService::kSharedResource);
  edm::Service<TFileService> fs;
  hPt_ = fs->make<TH1F>("muon_pt", ";muon p_{T} [GeV];muons", 100, 0., 200.);
}

void DemoAnalyzer::analyze(const edm::Event& iEvent, const edm::EventSetup&) {
  for (const pat::Muon& mu : iEvent.get(muonToken_)) {
    if (mu.pt() > minPt_)
      hPt_->Fill(mu.pt());
  }
}

void DemoAnalyzer::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.add<edm::InputTag>("muons", edm::InputTag("slimmedMuons"));
  desc.add<double>("minPt", 5.0);
  descriptions.add("demoAnalyzer", desc);
}

DEFINE_FWK_MODULE(DemoAnalyzer);
```
- Tokens are made in the constructor with `consumes<>()`; reading an undeclared product throws. `iEvent.get(token)`
  throws when the product is missing; for optional products use `getHandle(token)` and `isValid()`.
- `one::` modules with `SharedResources` (needed for `TFileService`) do not run concurrently: heavy work in
  multithreaded jobs belongs in `edm::global` or `edm::stream` modules.
- `fillDescriptions` validates the parameters and makes scram generate
  `cfipython/<arch>/<Sub>/<Pkg>/demoAnalyzer_cfi.py`, importable with its defaults.

`test/demo_cfg.py`:
```python
import FWCore.ParameterSet.Config as cms
from FWCore.ParameterSet.VarParsing import VarParsing

options = VarParsing("analysis")  # provides inputFiles, outputFile, maxEvents
options.setDefault("outputFile", "demo_hists.root")
options.parseArguments()

process = cms.Process("Demo")
process.load("FWCore.MessageService.MessageLogger_cfi")
process.MessageLogger.cerr.FwkReport.reportEvery = 1000

process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))
process.source = cms.Source("PoolSource", fileNames=cms.untracked.vstring(options.inputFiles))
process.TFileService = cms.Service("TFileService", fileName=cms.string(options.outputFile))

from Demo.DemoAnalyzer.demoAnalyzer_cfi import demoAnalyzer
process.demo = demoAnalyzer.clone(minPt=10.0)
process.p = cms.Path(process.demo)
```
`inputFiles_load=files.txt` (one file per line) for long lists; `cmsRun -n 4 cfg.py` for 4 threads.

## 4. Build and run
```
cd $CMSSW_BASE/src && scram b -j 8
python3 Demo/DemoAnalyzer/test/demo_cfg.py          # parses?
cmsRun Demo/DemoAnalyzer/test/demo_cfg.py \
  inputFiles=root://eospublic.cern.ch//eos/opendata/cms/Run2015D/SingleElectron/MINIAOD/08Jun2016-v1/10000/001A703B-B52E-E611-BA13-0025905A60B6.root \
  maxEvents=2000 outputFile=hists.root
```
Because `maxEvents` was set, `VarParsing("analysis")` writes `hists_numEvent2000.root`, not `hists.root`. The
histogram is under the module label, `demo/muon_pt` (113 entries). Read it with the file kept in a variable
(`f = ROOT.TFile(...); h = f.Get("demo/muon_pt")`): `ROOT.TFile(...).Get(...)` on one line closes the file, which
deletes the histogram.

## 5. Adapting it
| Want to | Change |
|---|---|
| Read another collection | an `EDGetTokenT<...>`, its `#include`, the `<use>` in BuildFile.xml, a `desc.add<>()` |
| Require a trigger | an `HLTHighLevel` EDFilter before the analyzer in the Path (`TriggerResultsTag`, `HLTPaths` with wildcards, `andOr=True` for OR, `throw=True` to fail on unknown paths) |
| Write a TTree | `fs->make<TTree>(...)`, branches bound to members, `Fill()` once per event |
| Add products | `mkedprod`; `produces<>()` token and `iEvent.emplace(putToken, ...)` |
| Run multithreaded | `edm::global::EDAnalyzer` or `edm::stream::`; `cmsRun -n 4` |
