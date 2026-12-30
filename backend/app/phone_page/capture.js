// Runs in the audio thread. Hands on the microphone's sound in pieces of a quarter second, each
// with the moment it was recorded, so nothing depends on how busy the page is.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.size = Math.round(sampleRate / 4)
    this.fresh()
  }
  fresh() {
    this.piece = new Int16Array(this.size)
    this.filled = 0
  }
  process([input]) {
    const sound = input[0]
    if (!sound) return true
    for (let i = 0; i < sound.length; i++) {
      if (this.filled === 0) this.began = currentTime + i / sampleRate
      this.piece[this.filled++] = Math.max(-1, Math.min(1, sound[i])) * 32767
      if (this.filled === this.size) {
        this.port.postMessage({ began: this.began, sound: this.piece.buffer }, [this.piece.buffer])
        this.fresh()
      }
    }
    return true
  }
}
registerProcessor('capture', Capture)
