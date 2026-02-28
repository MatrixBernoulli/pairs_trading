# 🤖 Sistema Automatizado de Pairs Trading para Acciones US

## 📋 Tabla de Contenidos

1. [Características del Sistema](#características-del-sistema)
2. [Diferencias vs. Sistema Forex](#diferencias-vs-sistema-forex)
3. [Instalación y Configuración](#instalación-y-configuración)
4. [Estructura del Sistema](#estructura-del-sistema)
5. [Flujo de Trabajo Automatizado](#flujo-de-trabajo-automatizado)
6. [Gestión de Riesgo](#gestión-de-riesgo)
7. [Monitoreo y Logging](#monitoreo-y-logging)
8. [Troubleshooting](#troubleshooting)
9. [Mejoras y Optimización](#mejoras-y-optimización)

---

## 🎯 Características del Sistema

### ✅ Completamente Automatizado

- **Rebalanceo semanal automático**: Cada 7 días recalcula pares óptimos
- **Ejecución automática**: Abre y cierra posiciones sin intervención manual
- **Cálculo de lotaje**: Determina automáticamente cuántas acciones comprar
- **Gestión de riesgo**: Controla exposición y límites de capital
- **Logging completo**: Registra todas las operaciones y decisiones
- **Persistencia de estado**: Guarda estado entre reinicios

### 🔄 Ciclo de Vida del Sistema

```
1. INICIO
   ↓
2. REBALANCEO (cada 7 días)
   - Descargar datos históricos (2 semanas)
   - Seleccionar 5 mejores pares
   - Calcular parámetros estadísticos
   ↓
3. MONITOREO CONTINUO (cada 5 minutos)
   - Obtener precios actuales
   - Calcular Z-Score
   - Generar señales
   - Ejecutar operaciones
   ↓
4. GESTIÓN DE POSICIONES
   - Abrir posiciones cuando Z > ±2.0
   - Cerrar cuando Z < ±0.5
   - Stop Loss cuando Z > ±3.0
   ↓
Repetir desde paso 3 →
```

---

## 🆚 Diferencias vs. Sistema Forex

| Aspecto | Forex (Original) | Acciones US (Este Sistema) |
|---------|------------------|----------------------------|
| **Símbolos** | Pares de divisas (EURUSD/GBPUSD) | Acciones US (AAPL/MSFT) |
| **Timeframe** | H1 (1 hora) | H1 (1 hora) |
| **Lotaje** | Lotes estándar/mini (0.01, 0.1) | Número de acciones (1, 10, 100) |
| **Spread** | Muy bajo (~2 pips) | Variable por acción |
| **Horario** | 24/5 | 9:30-16:00 EST |
| **Capital mínimo** | ~$1,000 | ~$5,000 (por diversificación) |
| **Cálculo de tamaño** | Por riesgo en pips | Por riesgo en dólares |
| **Rebalanceo** | Opcional | **Automático semanal** |
| **Selección de pares** | Manual | **Automática por distancia** |

---

## 🔧 Instalación y Configuración

### Paso 1: Requisitos Previos

```bash
# Python 3.8+
python --version

# Instalar dependencias
pip install MetaTrader5 pandas numpy python-dotenv
```

### Paso 2: Configurar .env

Crea un archivo `.env` en el mismo directorio del script:

```bash
MT5_PATH=C:\\Program Files\\MetaTrader 5\\terminal64.exe
MT5_LOGIN=12345678
MT5_SERVER=Pepperstone-Demo
MT5_PASSWORD=tu_password_aqui
```

### Paso 3: Estructura de Directorios

El sistema creará automáticamente:

```
project/
├── pairs_trading_stocks_automated.py
├── .env
├── data/          # Datos históricos guardados
├── logs/          # Logs diarios del sistema
└── state/         # Estado del sistema (posiciones, pares activos)
```

### Paso 4: Configuración del Sistema

En el script, puedes ajustar estos parámetros en la clase `Config`:

```python
class Config:
    # Períodos (en horas)
    FORMATION_PERIOD = 14 * 24  # 2 semanas de formación
    TRADING_PERIOD = 7 * 24     # 1 semana de trading
    
    # Parámetros de trading
    NUM_PAIRS = 5               # Número de pares simultáneos
    ENTRY_ZSCORE = 2.0          # Umbral de entrada
    EXIT_ZSCORE = 0.5           # Umbral de salida
    STOP_LOSS_ZSCORE = 3.0      # Stop loss
    
    # Gestión de riesgo
    RISK_PER_PAIR = 0.02        # 2% por par
    MAX_TOTAL_RISK = 0.10       # 10% total máximo
    MIN_CORRELATION = 0.70      # Correlación mínima
    
    # Tamaños para acciones
    MIN_SHARES = 1              # Mínimo 1 acción
    MAX_POSITION_SIZE = 0.20    # Máximo 20% del capital
    
    # Rebalanceo
    REBALANCE_DAYS = 7          # Cada 7 días
    REBALANCE_HOUR = 16         # A las 16:00 UTC (11:00 AM EST)
```

---

## 🏗️ Estructura del Sistema

### Módulos Principales

#### 1. **Config**
Configuración centralizada de todos los parámetros.

#### 2. **MT5Connection**
```python
# Gestiona la conexión a MetaTrader 5
mt5_conn = MT5Connection()
mt5_conn.connect()
account = mt5_conn.get_account_info()
```

#### 3. **DataManager**
```python
# Descarga y gestiona datos históricos
data_mgr = DataManager(mt5_conn)
stocks = data_mgr.get_us_stocks()
prices = data_mgr.download_historical_data(stocks, bars=500)
```

#### 4. **PairSelector**
```python
# Selecciona mejores pares por distancia mínima
best_pairs = PairSelector.find_best_pairs(
    prices, 
    formation_period=336,  # 14 días × 24 horas
    num_pairs=5,
    min_correlation=0.70
)
# Retorna: [('AAPL', 'MSFT', 123.45), ...]
```

#### 5. **PairsStrategy**
```python
# Estrategia individual para un par
strategy = PairsStrategy('AAPL', 'MSFT')
strategy.fit(prices)  # Calcular parámetros estadísticos
zscore = strategy.calculate_zscore(price1, price2)
signal = strategy.generate_signal(price1, price2)
# signal: 1 (long), -1 (short), 0 (exit), None (hold)
```

#### 6. **PositionManager**
```python
# Gestiona posiciones y calcula lotaje
pos_mgr = PositionManager(mt5_conn)

# Calcular cuántas acciones comprar
shares = pos_mgr.calculate_position_size('AAPL', price=150, risk_amount=1000)

# Abrir posición de par
pos_mgr.open_pair_position('AAPL', 'MSFT', signal=1, price1=150, price2=300, risk_per_pair=2000)

# Cerrar posición
pos_mgr.close_pair_position('AAPL', 'MSFT', price1=155, price2=305)
```

#### 7. **PairsTradingSystem**
```python
# Sistema principal orquestador
system = PairsTradingSystem()
system.initialize()
system.rebalance_pairs()  # Seleccionar nuevos pares
system.check_signals()    # Verificar señales
system.run()              # Loop infinito
```

---

## 🔄 Flujo de Trabajo Automatizado

### Rebalanceo Semanal (Domingo 11:00 AM EST)

```python
def rebalance_pairs():
    """
    Ejecutado cada 7 días automáticamente
    """
    # 1. Cerrar todas las posiciones existentes
    close_all_positions()
    
    # 2. Descargar datos históricos
    #    - 643 acciones US disponibles
    #    - 2 semanas (336 barras de H1) para formación
    #    - 1 semana (168 barras) para período de trading
    stocks = get_us_stocks()
    prices = download_historical_data(stocks, bars=504)  # 336 + 168
    
    # 3. Calcular distancia para todos los pares posibles
    #    - ~206,000 pares potenciales (643 × 642 / 2)
    #    - Filtrar por correlación > 0.70
    #    - Calcular suma de distancias cuadradas
    
    # 4. Seleccionar top 5 pares
    #    - Menor distancia = más cointegrados
    #    - Sin repetir acciones
    best_pairs = [
        ('AAPL', 'MSFT'),
        ('JPM', 'BAC'),
        ('XOM', 'CVX'),
        ('PFE', 'JNJ'),
        ('KO', 'PEP')
    ]
    
    # 5. Crear estrategias
    for stock1, stock2 in best_pairs:
        strategy = PairsStrategy(stock1, stock2)
        strategy.fit(prices)  # Calcular mean y std del spread
        active_pairs.append(strategy)
    
    # 6. Guardar estado
    last_rebalance = now()
```

### Monitoreo Continuo (Cada 5 Minutos)

```python
def check_signals():
    """
    Loop continuo que se ejecuta cada 5 minutos
    """
    for strategy in active_pairs:
        # 1. Obtener precios actuales
        price1 = get_current_price(strategy.stock1)  # Ej: AAPL @ $150.25
        price2 = get_current_price(strategy.stock2)  # Ej: MSFT @ $350.80
        
        # 2. Calcular spread y Z-Score
        spread = price1 - price2  # $150.25 - $350.80 = -$200.55
        zscore = (spread - mean_spread) / std_spread  # Ej: -2.15
        
        # 3. Generar señal
        if no position:
            if zscore <= -2.0:
                signal = 1   # LONG: comprar AAPL, vender MSFT
            elif zscore >= 2.0:
                signal = -1  # SHORT: vender AAPL, comprar MSFT
            else:
                signal = 0   # NEUTRAL
        
        else:  # position open
            if abs(zscore) <= 0.5:
                signal = 0   # EXIT (reversión a la media)
            elif abs(zscore) >= 3.0:
                signal = 0   # STOP LOSS
            else:
                signal = None  # HOLD
        
        # 4. Ejecutar operación
        if signal == 1 and not position:
            open_pair_position(stock1, stock2, LONG)
        
        elif signal == 0 and position:
            close_pair_position(stock1, stock2)
```

### Cálculo de Lotaje para Acciones

```python
def calculate_position_size(symbol, price, risk_amount):
    """
    Calcular cuántas acciones comprar
    
    Ejemplo:
        symbol = 'AAPL'
        price = $150
        risk_amount = $2,000 (2% de $100,000)
        
    Returns:
        13 shares (int)
    """
    # 1. Calcular máximo de acciones posible
    max_shares = risk_amount / price
    # $2,000 / $150 = 13.33 shares
    
    # 2. Redondear hacia abajo
    shares = int(max_shares)  # 13 shares
    
    # 3. Aplicar mínimos y máximos del broker
    symbol_info = mt5.symbol_info(symbol)
    min_lot = symbol_info.volume_min  # Ej: 1
    max_lot = symbol_info.volume_max  # Ej: 10,000
    lot_step = symbol_info.volume_step  # Ej: 1
    
    # 4. Ajustar
    shares = max(min_lot, min(max_lot, shares))
    shares = round(shares / lot_step) * lot_step
    
    return shares  # 13
```

### Ejemplo de Operación Completa

```python
# ESCENARIO: AAPL está infravalorado vs MSFT

# 1. SEÑAL DE ENTRADA (Z-Score = -2.15)
# Precios actuales:
#   AAPL: $150.25
#   MSFT: $350.80
#   Spread: -$200.55
#   Mean spread: -$180.00
#   Std spread: $9.50
#   Z-Score: (-200.55 - (-180)) / 9.50 = -2.16

# 2. DECISIÓN
signal = 1  # LONG (comprar AAPL, vender MSFT)

# 3. CÁLCULO DE LOTAJE
capital = $100,000
risk_per_pair = $100,000 × 0.02 = $2,000
risk_per_leg = $2,000 / 2 = $1,000

shares_AAPL = calculate_position_size('AAPL', 150.25, 1000) = 6 shares
shares_MSFT = calculate_position_size('MSFT', 350.80, 1000) = 2 shares

# 4. EJECUCIÓN
#   BUY 6 AAPL @ $150.25 = $901.50
#   SELL 2 MSFT @ $350.80 = $701.60
#   Total invertido: ~$1,603

# 5. MONITOREO
# Cada 5 minutos se recalcula Z-Score

# 6. SALIDA (Z-Score = -0.45)
# Precios nuevos:
#   AAPL: $153.00 (subió $2.75)
#   MSFT: $349.20 (bajó $1.60)
#   Nuevo spread: -$196.20
#   Z-Score: (-196.20 - (-180)) / 9.50 = -1.71 → ahora -0.45

# 7. CERRAR POSICIÓN
#   SELL 6 AAPL @ $153.00 = $918.00 (ganancia: $16.50)
#   BUY 2 MSFT @ $349.20 = $698.40 (ganancia: $3.20)
#   P&L total: $19.70
#   ROI: $19.70 / $1,603 = 1.23%
```

---

## 🛡️ Gestión de Riesgo

### Niveles de Protección

#### 1. **A Nivel de Par Individual**

```python
# Por cada par:
RISK_PER_PAIR = 2% del capital

# Ejemplo con capital de $100,000:
risk_per_pair = $100,000 × 0.02 = $2,000

# Se divide entre las 2 piernas:
risk_leg1 = $1,000  # Para comprar Stock1
risk_leg2 = $1,000  # Para vender Stock2
```

#### 2. **A Nivel de Portfolio**

```python
# Con 5 pares activos:
total_risk = 5 pares × 2% = 10% del capital máximo

# Límite configurado:
MAX_TOTAL_RISK = 0.10  # 10%

# El sistema NO abrirá más de 5 pares simultáneamente
```

#### 3. **Stop Loss Dinámico**

```python
# Stop Loss por Z-Score extremo
STOP_LOSS_ZSCORE = 3.0

# Si |Z-Score| > 3.0 → CERRAR INMEDIATAMENTE
# Esto representa ~3 desviaciones estándar
# Probabilidad < 0.3% de ocurrir en distribución normal
```

#### 4. **Límites de Posición**

```python
# Por acción individual:
MAX_POSITION_SIZE = 0.20  # Máximo 20% del capital en una acción

# Mínimo de acciones:
MIN_SHARES = 1  # No abrir posiciones microscópicas
```

### Matriz de Riesgo

| Capital | Pares | Riesgo/Par | Riesgo Total | Capital Arriesgado |
|---------|-------|------------|--------------|-------------------|
| $10,000 | 5 | 2% | 10% | $1,000 |
| $50,000 | 5 | 2% | 10% | $5,000 |
| $100,000 | 5 | 2% | 10% | $10,000 |

---

## 📊 Monitoreo y Logging

### Sistema de Logs

El sistema genera logs detallados:

```
logs/
└── pairs_trading_20260215.log
```

Ejemplo de log:

```
2026-02-15 09:30:00 | INFO | ================================================================
2026-02-15 09:30:00 | INFO | INITIALIZING PAIRS TRADING SYSTEM
2026-02-15 09:30:00 | INFO | ================================================================
2026-02-15 09:30:01 | INFO | Connected to MT5 | Account: 61466346 | Balance: $100,000.00
2026-02-15 09:30:02 | INFO | ================================================================
2026-02-15 09:30:02 | INFO | REBALANCING PAIRS
2026-02-15 09:30:02 | INFO | ================================================================
2026-02-15 09:30:05 | INFO | Found 643 US stocks
2026-02-15 09:35:42 | INFO | Downloaded data: 504 bars, 612 symbols
2026-02-15 09:36:15 | INFO | Finding best 5 pairs from 612 stocks...
2026-02-15 09:38:20 | INFO | Selected pair: AAPL / MSFT | Distance: 1234.56 | Corr: 0.876
2026-02-15 09:38:21 | INFO | Selected pair: JPM / BAC | Distance: 456.78 | Corr: 0.912
2026-02-15 09:38:22 | INFO | Selected pair: XOM / CVX | Distance: 234.90 | Corr: 0.889
2026-02-15 09:38:23 | INFO | Selected pair: PFE / JNJ | Distance: 567.12 | Corr: 0.834
2026-02-15 09:38:24 | INFO | Selected pair: KO / PEP | Distance: 123.45 | Corr: 0.901
2026-02-15 09:38:25 | INFO | Fitted AAPL/MSFT | Mean: -200.15 | Std: 12.34
2026-02-15 09:38:26 | INFO | Rebalanced 5 pairs
2026-02-15 09:38:26 | INFO | Waiting 300 seconds...

2026-02-15 09:43:26 | INFO | SIGNAL: AAPL_MSFT | Z-Score: -2.145 | Signal: LONG
2026-02-15 09:43:26 | INFO | Opening pair position: AAPL (6 shares) / MSFT (2 shares) | Signal: 1
2026-02-15 09:43:27 | INFO | Order executed: AAPL | BUY | 6 shares @ $150.25
2026-02-15 09:43:28 | INFO | Order executed: MSFT | SELL | 2 shares @ $350.80
2026-02-15 09:43:28 | INFO | Successfully opened pair position: AAPL_MSFT
2026-02-15 09:43:28 | INFO | Waiting 300 seconds...

2026-02-15 10:28:26 | INFO | EXIT: AAPL_MSFT | Z-Score: -0.432
2026-02-15 10:28:26 | INFO | Closing pair position: AAPL_MSFT
2026-02-15 10:28:27 | INFO | Order executed: AAPL | SELL | 6 shares @ $153.00
2026-02-15 10:28:28 | INFO | Order executed: MSFT | BUY | 2 shares @ $349.20
2026-02-15 10:28:28 | INFO | Closed AAPL_MSFT | P&L Stock1: $16.50 | P&L Stock2: $3.20 | Total: $19.70
```

### Estado del Sistema

El sistema guarda su estado en:

```
state/
└── system_state.json
```

Contenido:

```json
{
  "last_rebalance": "2026-02-15T09:30:00+00:00",
  "active_pairs": [
    {
      "stock1": "AAPL",
      "stock2": "MSFT",
      "current_position": "long"
    },
    {
      "stock1": "JPM",
      "stock2": "BAC",
      "current_position": null
    }
  ],
  "open_positions": [
    {
      "stock1": "AAPL",
      "stock2": "MSFT",
      "shares1": 6,
      "shares2": 2,
      "entry_price1": 150.25,
      "entry_price2": 350.80,
      "signal": 1,
      "opened_at": "2026-02-15T09:43:26+00:00"
    }
  ]
}
```

---

## 🔧 Troubleshooting

### Problema 1: "No se descargó data para ningún símbolo"

**Causa**: Rango de fechas incorrecto o símbolos no disponibles

**Solución**:
```python
# Verificar símbolos disponibles
stocks = mt5.symbols_get("*.US")
print(f"Total symbols: {len(stocks)}")

# Verificar filtro
stocks_filtered = [s for s in stocks if "Markets\\Stocks" in (s.path or "")]
print(f"Filtered: {len(stocks_filtered)}")

# Si tienes 0 filtrados, ajusta el filtro en DataManager.get_us_stocks()
```

### Problema 2: "Order send failed: TRADE_RETCODE_NO_MONEY"

**Causa**: Capital insuficiente

**Solución**:
```python
# Reducir riesgo por par
Config.RISK_PER_PAIR = 0.01  # 1% en vez de 2%

# O reducir número de pares
Config.NUM_PAIRS = 3  # 3 en vez de 5
```

### Problema 3: "Failed to download historical data"

**Causa**: Timeframe o cantidad de barras no disponible

**Solución**:
```python
# Reducir barras solicitadas
Config.FORMATION_PERIOD = 7 * 24  # 1 semana en vez de 2
Config.TRADING_PERIOD = 3 * 24    # 3 días en vez de 7
```

### Problema 4: Sistema no rebalancea

**Causa**: Hora de rebalanceo no coincide

**Solución**:
```python
# Ajustar hora de rebalanceo
Config.REBALANCE_HOUR = 14  # 14:00 UTC (9:00 AM EST)

# O forzar rebalanceo manual:
system.rebalance_pairs()
```

### Problema 5: "No valid pairs found"

**Causa**: Correlación mínima muy alta

**Solución**:
```python
# Reducir correlación mínima
Config.MIN_CORRELATION = 0.60  # 0.60 en vez de 0.70
```

---

## 🚀 Mejoras y Optimización

### Mejoras Sugeridas

#### 1. **Backtesting Completo**

Agregar un modo backtest antes de trading en vivo:

```python
def backtest_mode(self, start_date, end_date):
    """Ejecutar backtest histórico"""
    # Descargar datos históricos completos
    # Simular rebalanceos semanales
    # Calcular métricas (Sharpe, drawdown, win rate)
    pass
```

#### 2. **Optimización de Parámetros**

Grid search para encontrar mejores parámetros:

```python
def optimize_parameters(self):
    """Optimizar entry_zscore, exit_zscore, etc."""
    for entry in [1.5, 2.0, 2.5]:
        for exit in [0.3, 0.5, 0.7]:
            # Ejecutar backtest
            # Evaluar rendimiento
            pass
```

#### 3. **Diversificación Sectorial**

Seleccionar pares de diferentes sectores:

```python
def select_pairs_by_sector(self):
    """Evitar concentración sectorial"""
    sectors = {
        'AAPL': 'Tech',
        'MSFT': 'Tech',
        'JPM': 'Finance',
        'BAC': 'Finance',
        # ...
    }
    # Seleccionar máximo 2 pares del mismo sector
```

#### 4. **Alertas por Email/SMS**

Notificaciones cuando se abren/cierran posiciones:

```python
def send_alert(self, message):
    """Enviar alerta"""
    import smtplib
    # Configurar y enviar email
    pass
```

#### 5. **Dashboard Web**

Interfaz web para monitoreo en tiempo real:

```python
from flask import Flask, render_template

app = Flask(__name__)

@app.route('/')
def dashboard():
    return render_template('dashboard.html', 
        pairs=system.active_pairs,
        positions=system.position_manager.positions
    )
```

#### 6. **Machine Learning para Selección de Pares**

Usar ML para predecir qué pares tendrán mejor rendimiento:

```python
from sklearn.ensemble import RandomForestRegressor

def ml_pair_selection(self, prices):
    """Usar ML para seleccionar pares"""
    # Extraer features (volatilidad, correlación, etc.)
    # Entrenar modelo con pares históricos exitosos
    # Predecir mejores pares futuros
    pass
```

---

## 📈 Ejemplo de Uso

### Ejecución Básica

```bash
# 1. Asegurar que MT5 está abierto y conectado

# 2. Ejecutar el sistema
python pairs_trading_stocks_automated.py

# El sistema:
# - Se conecta a MT5
# - Realiza rebalanceo inicial (si es primera vez)
# - Entra en loop de monitoreo continuo
# - Rebalancea automáticamente cada 7 días
```

### Ejecución con VPS

Para trading 24/7, usa un VPS:

```bash
# En el VPS:
# 1. Instalar Python y dependencias
# 2. Instalar MT5
# 3. Configurar .env
# 4. Ejecutar en screen o tmux

screen -S pairs_trading
python pairs_trading_stocks_automated.py

# Detach: Ctrl+A, D
# Reattach: screen -r pairs_trading
```

### Monitoreo

```bash
# Ver logs en tiempo real
tail -f logs/pairs_trading_20260215.log

# Ver estado del sistema
cat state/system_state.json

# Ver datos guardados
ls -lh data/
```

---

## 📝 Checklist de Puesta en Producción

Antes de ejecutar en cuenta real:

- [ ] **Backtest completado** (al menos 6 meses de datos)
- [ ] **Demo trading exitoso** (al menos 1 mes)
- [ ] **Capital adecuado** (mínimo $5,000, ideal $10,000+)
- [ ] **VPS configurado** (para ejecución 24/7)
- [ ] **Alertas configuradas** (email o SMS)
- [ ] **Plan de contingencia** (qué hacer si falla)
- [ ] **Límites de drawdown** definidos
- [ ] **Rebalanceo probado** (simular al menos 2 rebalanceos)
- [ ] **Gestión de errores** probada (desconexiones, etc.)
- [ ] **Logs revisados** (sin errores o warnings críticos)

---

## 🎓 Recursos de Aprendizaje

### Papers Académicos

1. **"Pairs Trading: Quantitative Methods and Analysis"** - Vidyamurthy
2. **"Statistical Arbitrage in the U.S. Equities Market"** - Avellaneda & Lee
3. **"Cointegration and Tests of Present Value Models"** - Campbell & Shiller

### Libros

1. **"Algorithmic Trading"** - Ernest Chan (Capítulo sobre Mean Reversion)
2. **"Quantitative Trading"** - Ernest Chan
3. **"Trading Pairs"** - Mark Whistler

### Cursos Online

- QuantInsti: Statistical Arbitrage
- Coursera: Trading Strategies in Emerging Markets
- Udemy: Pairs Trading with Python

---

## ⚠️ Disclaimer

**RIESGO**: El trading de acciones conlleva riesgo de pérdida de capital.

**EDUCACIÓN**: Este sistema es para fines educativos y de investigación.

**RESPONSABILIDAD**: Opera solo con capital que puedas permitirte perder.

**BACKTESTING**: El rendimiento pasado no garantiza resultados futuros.

**REGULACIÓN**: Consulta con un asesor financiero antes de operar.

---

**¡Buena suerte con tu pairs trading automatizado! 📈🤖**
