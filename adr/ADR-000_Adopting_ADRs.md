# **ADR-000: Adopting Architecture Decision Records (ADRs)**

Date: 2025-11-22  
Deciders: Mason
Domain: Process & Documentation

## **Context**

The project has transitioned from research/prototyping to a production phase. The codebase also now involves a complex intersection of domains. Previously, project knowledge was maintained in lengthy, unstructured markdown chat logs which led to Context Bloat and Knowledge Decay.

## **Decision**

We will adopt Architecture Decision Records (ADRs) as the primary method for tracking significant engineering decisions.

This is a customized template inspired by documentation from joelparkerhenderson. This template is optimized for Cyber-Physical Systems.

**We will retroactively extract key decisions from the prototype phase into ADRs 001-010 to preserve institutional knowledge before archiving the legacy chat logs.**

## **Technical Details**

* **Format:** Markdown files stored in adr/.  
* **Naming Convention:** ADR-NNN_Short\_Title.md (e.g., ADR-001_Power\_Supply\_Selection.md).  
* **Immutability:** Once accepted, ADRs should strictly be immutable. If a decision is reversed, a new ADR is created that supersedes the old one.  
* **AI Context:** These files will serve as the "Long-Term Memory" for future AI sessions. When starting a new task, the relevant ADRs should be provided to the context window to establish constraints.

## **Alternatives Considered**

* **Continuing with Chat Logs:** Rejected. Too verbose; high token cost; low signal-to-noise ratio.  
* **Wiki/Confluence:** Rejected. Documentation must live alongside the code in the Git repository to ensure version alignment (Docs-as-Code).  
* **Inline Code Comments:** Rejected. Comments explain how code works, but rarely explain why a hardware component was chosen or why an alternative was rejected.

## **Consequences**

* **Positive:** Future development (human or AI) will have instant access to hard constraints (e.g., "Do not exceed 50k points in the cloud or the Pi throttles").  
* **Positive:** Clear separation of concerns between software logic and physical reality.  
* **Negative:** Requires discipline to write a document before/after implementation.  
* **Negative:** "Meta-work" overhead during the transition phase.