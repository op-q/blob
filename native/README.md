# Native

Native modules are reserved for proven boundaries:

- `audio_engine/`: low-latency audio, wake word, or local DSP work
- `tool_runner/`: isolated high-performance tool execution

The default is still Python for the product brain. Add Rust here only when a
specific performance, safety, or packaging need earns it.

