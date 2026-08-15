// Tindeq Progressor PC Web Dashboard Frontend Controller

class TindeqApp {
    constructor() {
        this.ws = null;
        this.unit = 'kg'; // 'kg', 'lbs', 'N'
        this.unitMultiplier = 1.0;
        
        this.forceHistory = []; // max 400 points (~5s window at 80Hz)
        this.maxForce = 0.0;
        this.rfd100 = 0.0;
        this.rfd200 = 0.0;
        this.peakHeld = 0.0;

        this.canvas = document.getElementById('forceCanvas');
        this.ctx = this.canvas ? this.canvas.getContext('2d') : null;
        
        this.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        this.initEventListeners();
        this.resizeCanvas();
        this.connectWebSocket();
        
        requestAnimationFrame(this.renderLoop.bind(this));
    }

    initEventListeners() {
        const btnConnect = document.getElementById('btn-scan-connect');
        if (btnConnect) {
            btnConnect.addEventListener('click', async () => {
                btnConnect.disabled = true;
                btnConnect.innerHTML = '<span class="btn-icon">⏳</span> Scanning BLE...';
                const res = await this.postAPI('/api/connect');
                btnConnect.disabled = false;
                if (res && res.connected) {
                    btnConnect.innerHTML = '<span class="btn-icon">✅</span> Connected';
                } else {
                    btnConnect.innerHTML = '<span class="btn-icon">📶</span> Connect Progressor BLE';
                    alert("Could not find active Tindeq device over BLE.\nPlease press the power button on your Tindeq (LED blinking) and try again.");
                }
            });
        }

        const btnMock = document.getElementById('btn-mock');
        if (btnMock) {
            btnMock.addEventListener('click', () => this.postAPI('/api/toggle-mock'));
        }

        const btnTare = document.getElementById('btn-tare');
        if (btnTare) {
            btnTare.addEventListener('click', async () => {
                await this.postAPI('/api/tare');
                this.peakHeld = 0.0;
            });
        }

        const btnStart = document.getElementById('btn-start-protocol');
        if (btnStart) {
            btnStart.addEventListener('click', () => {
                const proto = document.getElementById('protocol-select').value;
                this.postAPI('/api/start-protocol', { protocol: proto });
                const btnStop = document.getElementById('btn-stop-save');
                if (btnStop) btnStop.disabled = false;
                this.playBeep(880, 0.2); // Start Beep
            });
        }

        const btnStop = document.getElementById('btn-stop-save');
        if (btnStop) {
            btnStop.addEventListener('click', async () => {
                const hand = document.getElementById('hand-select').value;
                const edge = document.getElementById('edge-select').value;
                const grip = document.getElementById('grip-select').value;
                const res = await this.postAPI('/api/stop-save', { hand, edge_mm: edge, grip });
                btnStop.disabled = true;
                if (res && res.saved_file) {
                    alert(`Session Saved cleanly to:\n${res.saved_file}`);
                }
                this.playBeep(440, 0.4); // Stop Beep
            });
        }

        // Unit Switchers
        document.querySelectorAll('.unit-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                document.querySelectorAll('.unit-btn').forEach(b => b.classList.remove('active'));
                e.target.classList.add('active');
                this.unit = e.target.dataset.unit;
                if (this.unit === 'lbs') this.unitMultiplier = 2.20462;
                else if (this.unit === 'N') this.unitMultiplier = 9.80665;
                else this.unitMultiplier = 1.0;
            });
        });

        window.addEventListener('resize', () => this.resizeCanvas());
    }

    async postAPI(endpoint, data = {}) {
        try {
            const response = await fetch(endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            return await response.json();
        } catch (e) {
            console.error(`API Call failed: ${endpoint}`, e);
            return null;
        }
    }

    connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/telemetry`;
        
        this.ws = new WebSocket(wsUrl);
        
        this.ws.onopen = () => {
            console.log('WebSocket Connected');
        };

        this.ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            // Log every 60th message (~1/sec at 60fps) to avoid console flood
            if (!this._wsLogCount) this._wsLogCount = 0;
            this._wsLogCount++;
            if (this._wsLogCount % 60 === 1) {
                console.log('[WS DATA]', JSON.stringify(msg));
            }
            this.updateTelemetry(msg);
        };

        this.ws.onclose = () => {
            console.log('WebSocket Disconnected. Reconnecting in 2s...');
            setTimeout(() => this.connectWebSocket(), 2000);
        };
    }

    updateTelemetry(data) {
        if (!data) return;
        const force = (data.force_kg || 0.0) * this.unitMultiplier;
        const peak = (data.peak_kg || 0.0) * this.unitMultiplier;

        this.forceHistory.push(force);
        if (this.forceHistory.length > 400) {
            this.forceHistory.shift();
        }

        if (force > this.peakHeld) this.peakHeld = force;

        // Update UI Elements
        const elGauge = document.getElementById('gauge-force-val');
        if (elGauge) elGauge.textContent = force.toFixed(1);

        const elPeak = document.getElementById('val-peak');
        if (elPeak) elPeak.innerHTML = `${peak.toFixed(1)} <small class="unit-label">${this.unit}</small>`;

        const elRfd100 = document.getElementById('val-rfd100');
        if (elRfd100) elRfd100.innerHTML = `${((data.rfd_100 || 0) * this.unitMultiplier).toFixed(0)} <small class="unit-label">${this.unit}/s</small>`;

        const elRfd200 = document.getElementById('val-rfd200');
        if (elRfd200) elRfd200.innerHTML = `${((data.rfd_200 || 0) * this.unitMultiplier).toFixed(0)} <small class="unit-label">${this.unit}/s</small>`;

        const elTimer = document.getElementById('val-timer');
        if (elTimer) elTimer.textContent = data.state || 'IDLE';

        // Update Status Badges
        const dot = document.querySelector('.status-dot');
        const statusText = document.getElementById('ble-status-text');
        if (dot && statusText) {
            if (data.connected) {
                dot.className = 'status-dot connected';
                statusText.textContent = data.mock ? 'Mock Mode Active' : 'BLE Connected';
            } else {
                dot.className = 'status-dot disconnected';
                statusText.textContent = 'Disconnected';
            }
        }

        // Update Arc Gauge
        const arc = document.getElementById('gauge-arc');
        if (arc) {
            const maxDisplay = 80.0 * this.unitMultiplier;
            const percent = Math.min(1.0, Math.max(0.0, force / maxDisplay));
            const offset = 300 - (percent * 300);
            arc.setAttribute('stroke-dashoffset', offset);
        }
    }

    resizeCanvas() {
        if (!this.canvas) return;
        const wrapper = document.querySelector('.canvas-wrapper');
        if (wrapper && wrapper.clientWidth > 0 && wrapper.clientHeight > 0) {
            this.canvas.width = wrapper.clientWidth * window.devicePixelRatio;
            this.canvas.height = wrapper.clientHeight * window.devicePixelRatio;
        }
    }

    renderLoop() {
        if (!this.ctx || !this.canvas) {
            requestAnimationFrame(this.renderLoop.bind(this));
            return;
        }

        if (this.canvas.width === 0 || this.canvas.height === 0) {
            this.resizeCanvas();
        }

        const width = this.canvas.width;
        const height = this.canvas.height;
        this.ctx.clearRect(0, 0, width, height);

        // Draw Grid Lines
        this.ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
        this.ctx.lineWidth = 1;
        for (let y = 0; y < height; y += height / 4) {
            this.ctx.beginPath();
            this.ctx.moveTo(0, y);
            this.ctx.lineTo(width, y);
            this.ctx.stroke();
        }

        if (this.forceHistory.length >= 2) {
            // Plot Force Curve
            const maxVal = Math.max(60.0 * this.unitMultiplier, ...this.forceHistory);
            this.ctx.beginPath();
            this.ctx.strokeStyle = '#00f2fe';
            this.ctx.lineWidth = 3 * window.devicePixelRatio;
            
            const stepX = width / (this.forceHistory.length - 1);
            for (let i = 0; i < this.forceHistory.length; i++) {
                const x = i * stepX;
                const y = height - ((this.forceHistory[i] / maxVal) * (height - 40) + 20);
                if (i === 0) this.ctx.moveTo(x, y);
                else this.ctx.lineTo(x, y);
            }
            this.ctx.stroke();

            // Fill area under curve
            this.ctx.lineTo(width, height);
            this.ctx.lineTo(0, height);
            const grad = this.ctx.createLinearGradient(0, 0, 0, height);
            grad.addColorStop(0, 'rgba(0, 242, 254, 0.25)');
            grad.addColorStop(1, 'rgba(0, 242, 254, 0.0)');
            this.ctx.fillStyle = grad;
            this.ctx.fill();
        }

        requestAnimationFrame(this.renderLoop.bind(this));
    }

    playBeep(freq = 880, duration = 0.2) {
        try {
            const osc = this.audioCtx.createOscillator();
            const gain = this.audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
            gain.gain.setValueAtTime(0.1, this.audioCtx.currentTime);
            osc.connect(gain);
            gain.connect(this.audioCtx.destination);
            osc.start();
            osc.stop(this.audioCtx.currentTime + duration);
        } catch (e) {}
    }
}

window.addEventListener('DOMContentLoaded', () => {
    window.app = new TindeqApp();
});
