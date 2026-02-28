"""
Sistema Automatizado de Pairs Trading para Acciones US
=======================================================

Características:
- Selección automática de pares cada semana
- Cálculo de lotaje basado en capital disponible
- Ejecución automática de órdenes
- Monitoreo continuo de posiciones
- Rebalanceo semanal de pares
- Logging completo

Autor: Claude (Anthropic)
Versión: 1.0
"""

import os
import sys
import time
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Tuple, Optional
import json

import pandas as pd
import numpy as np
import MetaTrader5 as mt5
import pytz
from dotenv import load_dotenv
from heapq import nsmallest


# =============================================================================
# CONFIGURACIÓN
# =============================================================================

class Config:
    """Configuración centralizada del sistema"""
    
    # Períodos de formación y trading (en barras de 1 hora)
    FORMATION_PERIOD = 14 * 24  # 2 semanas en horas (14 días × 24 horas)
    TRADING_PERIOD = 7 * 24     # 1 semana en horas (7 días × 24 horas)
    
    # Parámetros de pairs trading
    NUM_PAIRS = 5               # Número de pares a operar simultáneamente
    ENTRY_ZSCORE = 2.0          # Z-Score para entrada
    EXIT_ZSCORE = 0.5           # Z-Score para salida
    STOP_LOSS_ZSCORE = 3.0      # Z-Score para stop loss
    
    # Gestión de riesgo
    RISK_PER_PAIR = 0.02        # 2% de riesgo por par
    MAX_TOTAL_RISK = 0.10       # 10% riesgo total máximo
    MIN_CORRELATION = 0.70      # Correlación mínima para considerar un par
    
    # Tamaños de lote para acciones
    MIN_SHARES = 1              # Mínimo de acciones a comprar
    MAX_POSITION_SIZE = 0.20    # Máximo 20% del capital por posición
    
    # Timeframe
    TIMEFRAME = mt5.TIMEFRAME_H1  # Barras de 1 hora
    
    # Rebalanceo
    REBALANCE_DAYS = 7          # Rebalancear cada 7 días
    REBALANCE_HOUR = 16         # A las 16:00 UTC (11:00 AM EST)
    
    # Directorios
    DATA_DIR = Path("data")
    LOG_DIR = Path("logs")
    STATE_DIR = Path("state")
    
    # Crear directorios si no existen
    DATA_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)
    STATE_DIR.mkdir(exist_ok=True)


# =============================================================================
# LOGGING
# =============================================================================

def setup_logging():
    """Configurar sistema de logging"""
    log_file = Config.LOG_DIR / f"pairs_trading_{datetime.now().strftime('%Y%m%d')}.log"
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s | %(levelname)s | %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    return logging.getLogger(__name__)


logger = setup_logging()


# =============================================================================
# CONEXIÓN A MT5
# =============================================================================

class MT5Connection:
    """Gestión de la conexión a MetaTrader 5"""
    
    def __init__(self):
        self.connected = False
        
    def connect(self) -> bool:
        """Conectar a MT5 usando credenciales del .env"""
        try:
            load_dotenv()
            
            MT5_PATH = os.getenv("MT5_PATH")
            MT5_LOGIN = int(os.getenv("MT5_LOGIN", "0"))
            MT5_SERVER = os.getenv("MT5_SERVER")
            MT5_PASS = os.getenv("MT5_PASSWORD")
            
            mt5.shutdown()  # Limpiar estado previo
            
            ok = mt5.initialize(
                path=MT5_PATH,
                login=MT5_LOGIN,
                server=MT5_SERVER,
                password=MT5_PASS
            )
            
            if not ok:
                logger.error(f"MT5 initialization failed: {mt5.last_error()}")
                return False
            
            account = mt5.account_info()
            if account is None:
                logger.error(f"Failed to get account info: {mt5.last_error()}")
                return False
            
            self.connected = True
            logger.info(f"Connected to MT5 | Account: {account.login} | Balance: ${account.balance:.2f}")
            return True
            
        except Exception as e:
            logger.error(f"Error connecting to MT5: {e}")
            return False
    
    def disconnect(self):
        """Desconectar de MT5"""
        if self.connected:
            mt5.shutdown()
            self.connected = False
            logger.info("Disconnected from MT5")
    
    def get_account_info(self) -> Optional[mt5.AccountInfo]:
        """Obtener información de la cuenta"""
        if not self.connected:
            return None
        return mt5.account_info()


# =============================================================================
# DESCARGA DE DATOS
# =============================================================================

class DataManager:
    """Gestión de descarga y almacenamiento de datos"""
    
    def __init__(self, mt5_connection: MT5Connection):
        self.mt5 = mt5_connection
    
    def get_us_stocks(self) -> List[str]:
        """Obtener lista de acciones US disponibles"""
        us_symbols = mt5.symbols_get("*.US")
        
        if us_symbols is None:
            logger.error(f"Failed to get US symbols: {mt5.last_error()}")
            return []
        
        # Filtrar solo acciones (Stocks)
        stocks = [
            s.name for s in us_symbols 
            if "Markets\\Stocks" in (s.path or "")
        ]
        
        logger.info(f"Found {len(stocks)} US stocks")
        return stocks
    
    def download_historical_data(
        self, 
        symbols: List[str], 
        bars: int,
        timeframe: int = Config.TIMEFRAME
    ) -> pd.DataFrame:
        """
        Descargar datos históricos de múltiples símbolos
        
        Args:
            symbols: Lista de símbolos
            bars: Número de barras a descargar
            timeframe: Timeframe de MT5
            
        Returns:
            DataFrame con precios de cierre en formato wide
        """
        all_close = []
        failed = []
        
        utc_to = datetime.now(pytz.UTC)
        
        for i, symbol in enumerate(symbols, 1):
            try:
                # Seleccionar símbolo
                if not mt5.symbol_select(symbol, True):
                    failed.append(symbol)
                    continue
                
                # Descargar datos
                rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
                
                if rates is None or len(rates) == 0:
                    failed.append(symbol)
                    continue
                
                # Convertir a DataFrame
                df = pd.DataFrame(rates)
                df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
                df = df.set_index('time').sort_index()
                
                # Agregar columna close
                if 'close' in df.columns:
                    all_close.append(df[['close']].rename(columns={'close': symbol}))
                
                if i % 50 == 0:
                    logger.info(f"Downloaded {i}/{len(symbols)} symbols")
                    
            except Exception as e:
                logger.warning(f"Error downloading {symbol}: {e}")
                failed.append(symbol)
        
        if failed:
            logger.warning(f"Failed to download {len(failed)} symbols: {failed[:10]}...")
        
        if not all_close:
            logger.error("No data downloaded for any symbol")
            return pd.DataFrame()
        
        # Concatenar todos los precios
        wide_close = pd.concat(all_close, axis=1).sort_index()
        
        # Eliminar columnas con muchos NaN (>20%)
        threshold = len(wide_close) * 0.8
        wide_close = wide_close.dropna(axis=1, thresh=threshold)
        
        logger.info(f"Downloaded data: {len(wide_close)} bars, {len(wide_close.columns)} symbols")
        
        return wide_close
    
    def save_data(self, df: pd.DataFrame, filename: str):
        """Guardar datos a disco"""
        filepath = Config.DATA_DIR / filename
        df.to_csv(filepath)
        logger.info(f"Saved data to {filepath}")
    
    def load_data(self, filename: str) -> pd.DataFrame:
        """Cargar datos desde disco"""
        filepath = Config.DATA_DIR / filename
        if not filepath.exists():
            logger.warning(f"File {filepath} does not exist")
            return pd.DataFrame()
        
        df = pd.read_csv(filepath, index_col=0, parse_dates=True)
        logger.info(f"Loaded data from {filepath}: {len(df)} rows")
        return df


# =============================================================================
# SELECCIÓN DE PARES
# =============================================================================

class PairSelector:
    """Selección de pares basada en distancia mínima"""
    
    @staticmethod
    def find_best_pairs(
        prices: pd.DataFrame,
        formation_period: int,
        num_pairs: int,
        min_correlation: float = Config.MIN_CORRELATION
    ) -> List[Tuple[str, str, float]]:
        """
        Encontrar los mejores pares basados en suma de distancias cuadradas
        
        Args:
            prices: DataFrame con precios
            formation_period: Número de barras para el período de formación
            num_pairs: Número de pares a seleccionar
            min_correlation: Correlación mínima requerida
            
        Returns:
            Lista de tuplas (stock1, stock2, distance)
        """
        logger.info(f"Finding best {num_pairs} pairs from {len(prices.columns)} stocks...")
        
        # Usar datos del período de formación
        formation_data = prices.iloc[-formation_period:]
        
        # Eliminar columnas con NaN en el período de formación
        formation_data = formation_data.dropna(axis=1)
        
        if len(formation_data.columns) < 2:
            logger.error("Not enough stocks with complete data")
            return []
        
        symbols = formation_data.columns.tolist()
        n = len(symbols)
        
        logger.info(f"Analyzing {n} stocks with complete data")
        
        # Calcular distancias entre todos los pares
        pair_distances = []
        
        for i in range(n):
            for j in range(i + 1, n):
                stock1 = symbols[i]
                stock2 = symbols[j]
                
                s1_prices = formation_data[stock1].values
                s2_prices = formation_data[stock2].values
                
                # Verificar correlación
                corr = np.corrcoef(s1_prices, s2_prices)[0, 1]
                
                if abs(corr) < min_correlation:
                    continue
                
                # Calcular distancia (suma de diferencias cuadradas)
                distance = np.sum((s1_prices - s2_prices) ** 2)
                
                pair_distances.append((stock1, stock2, distance, corr))
        
        if not pair_distances:
            logger.error("No pairs found with sufficient correlation")
            return []
        
        # Ordenar por distancia (menor = más similar)
        pair_distances.sort(key=lambda x: x[2])
        
        # Seleccionar los mejores pares
        best_pairs = []
        used_stocks = set()
        
        for stock1, stock2, dist, corr in pair_distances:
            # Evitar usar la misma acción en múltiples pares
            if stock1 in used_stocks or stock2 in used_stocks:
                continue
            
            best_pairs.append((stock1, stock2, dist))
            used_stocks.add(stock1)
            used_stocks.add(stock2)
            
            logger.info(f"Selected pair: {stock1} / {stock2} | Distance: {dist:.2f} | Corr: {corr:.3f}")
            
            if len(best_pairs) >= num_pairs:
                break
        
        logger.info(f"Selected {len(best_pairs)} pairs for trading")
        
        return best_pairs


# =============================================================================
# ESTRATEGIA DE PAIRS TRADING
# =============================================================================

class PairsStrategy:
    """Estrategia de pairs trading usando el método de distancia"""
    
    def __init__(
        self,
        stock1: str,
        stock2: str,
        formation_period: int = Config.FORMATION_PERIOD,
        entry_zscore: float = Config.ENTRY_ZSCORE,
        exit_zscore: float = Config.EXIT_ZSCORE,
        stop_loss_zscore: float = Config.STOP_LOSS_ZSCORE
    ):
        self.stock1 = stock1
        self.stock2 = stock2
        self.formation_period = formation_period
        self.entry_zscore = entry_zscore
        self.exit_zscore = exit_zscore
        self.stop_loss_zscore = stop_loss_zscore
        
        # Estado
        self.spread_mean = None
        self.spread_std = None
        self.current_position = None  # 'long', 'short', None
        self.entry_price1 = None
        self.entry_price2 = None
    
    def calculate_spread(self, price1: float, price2: float) -> float:
        """Calcular spread (distancia) entre dos precios"""
        return price1 - price2
    
    def fit(self, prices: pd.DataFrame):
        """
        Calcular parámetros estadísticos del spread
        
        Args:
            prices: DataFrame con precios históricos
        """
        if self.stock1 not in prices.columns or self.stock2 not in prices.columns:
            raise ValueError(f"Stocks {self.stock1} or {self.stock2} not in data")
        
        # Usar período de formación
        formation_data = prices[[self.stock1, self.stock2]].iloc[-self.formation_period:]
        
        # Calcular spread
        spread = formation_data[self.stock1] - formation_data[self.stock2]
        
        # Estadísticas
        self.spread_mean = spread.mean()
        self.spread_std = spread.std()
        
        logger.info(
            f"Fitted {self.stock1}/{self.stock2} | "
            f"Mean: {self.spread_mean:.4f} | Std: {self.spread_std:.4f}"
        )
    
    def calculate_zscore(self, price1: float, price2: float) -> float:
        """Calcular Z-Score del spread actual"""
        if self.spread_mean is None or self.spread_std is None:
            raise ValueError("Strategy not fitted. Call fit() first.")
        
        if self.spread_std == 0:
            return 0
        
        current_spread = self.calculate_spread(price1, price2)
        zscore = (current_spread - self.spread_mean) / self.spread_std
        
        return zscore
    
    def generate_signal(self, price1: float, price2: float) -> int:
        """
        Generar señal de trading
        
        Returns:
            1: Long (comprar stock1, vender stock2)
            -1: Short (vender stock1, comprar stock2)
            0: Exit o neutral
        """
        zscore = self.calculate_zscore(price1, price2)
        
        # Sin posición abierta
        if self.current_position is None:
            if zscore <= -self.entry_zscore:
                return 1  # Long
            elif zscore >= self.entry_zscore:
                return -1  # Short
            else:
                return 0  # Neutral
        
        # Con posición abierta - buscar salida
        else:
            # Salida normal (reversión a la media)
            if abs(zscore) <= self.exit_zscore:
                return 0  # Exit
            
            # Stop loss
            elif abs(zscore) >= self.stop_loss_zscore:
                return 0  # Exit (stop loss)
            
            else:
                return None  # Mantener posición


# =============================================================================
# GESTIÓN DE POSICIONES
# =============================================================================

class PositionManager:
    """Gestión de posiciones y cálculo de lotaje"""
    
    def __init__(self, mt5_connection: MT5Connection):
        self.mt5 = mt5_connection
        self.positions = {}  # {pair_id: position_info}
    
    def calculate_position_size(
        self,
        symbol: str,
        price: float,
        risk_amount: float
    ) -> int:
        """
        Calcular número de acciones a comprar
        
        Args:
            symbol: Símbolo de la acción
            price: Precio actual
            risk_amount: Cantidad de capital a arriesgar
            
        Returns:
            Número de acciones (shares)
        """
        # Para acciones, el tamaño de lote es número de acciones
        max_shares = int(risk_amount / price)
        
        # Aplicar límites
        shares = max(Config.MIN_SHARES, max_shares)
        
        # Verificar límites de broker
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            logger.warning(f"Could not get info for {symbol}")
            return shares
        
        # MT5 usa 'volume' para acciones como número de acciones
        min_lot = symbol_info.volume_min
        max_lot = symbol_info.volume_max
        lot_step = symbol_info.volume_step
        
        # Ajustar al step del broker
        shares = max(min_lot, min(max_lot, shares))
        shares = round(shares / lot_step) * lot_step
        
        return int(shares)
    
    def open_pair_position(
        self,
        stock1: str,
        stock2: str,
        signal: int,
        price1: float,
        price2: float,
        risk_per_pair: float
    ) -> bool:
        """
        Abrir posición de par
        
        Args:
            stock1: Primera acción
            stock2: Segunda acción
            signal: 1 (long) o -1 (short)
            price1: Precio de stock1
            price2: Precio de stock2
            risk_per_pair: Cantidad a arriesgar por par
            
        Returns:
            True si se abrió exitosamente
        """
        account = self.mt5.get_account_info()
        if account is None:
            logger.error("Could not get account info")
            return False
        
        # Calcular tamaño de posición para cada acción
        risk_per_leg = risk_per_pair / 2  # Dividir riesgo entre las dos piernas
        
        shares1 = self.calculate_position_size(stock1, price1, risk_per_leg)
        shares2 = self.calculate_position_size(stock2, price2, risk_per_leg)
        
        logger.info(
            f"Opening pair position: {stock1} ({shares1} shares) / "
            f"{stock2} ({shares2} shares) | Signal: {signal}"
        )
        
        # Determinar tipos de orden
        if signal == 1:  # Long stock1, Short stock2
            type1 = mt5.ORDER_TYPE_BUY
            type2 = mt5.ORDER_TYPE_SELL
        else:  # Short stock1, Long stock2
            type1 = mt5.ORDER_TYPE_SELL
            type2 = mt5.ORDER_TYPE_BUY
        
        # Abrir primera pierna
        success1 = self._send_order(stock1, shares1, type1, price1)
        
        if not success1:
            logger.error(f"Failed to open position on {stock1}")
            return False
        
        # Abrir segunda pierna
        success2 = self._send_order(stock2, shares2, type2, price2)
        
        if not success2:
            logger.error(f"Failed to open position on {stock2}")
            # Intentar cerrar la primera pierna
            self._send_order(
                stock1, 
                shares1, 
                mt5.ORDER_TYPE_SELL if type1 == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
                price1
            )
            return False
        
        # Guardar información de la posición
        pair_id = f"{stock1}_{stock2}"
        self.positions[pair_id] = {
            'stock1': stock1,
            'stock2': stock2,
            'shares1': shares1,
            'shares2': shares2,
            'entry_price1': price1,
            'entry_price2': price2,
            'signal': signal,
            'opened_at': datetime.now(pytz.UTC)
        }
        
        logger.info(f"Successfully opened pair position: {pair_id}")
        
        return True
    
    def close_pair_position(
        self,
        stock1: str,
        stock2: str,
        price1: float,
        price2: float
    ) -> bool:
        """Cerrar posición de par"""
        pair_id = f"{stock1}_{stock2}"
        
        if pair_id not in self.positions:
            logger.warning(f"No open position for {pair_id}")
            return False
        
        pos_info = self.positions[pair_id]
        
        logger.info(f"Closing pair position: {pair_id}")
        
        # Cerrar primera pierna (invertir la operación de apertura)
        if pos_info['signal'] == 1:
            type1 = mt5.ORDER_TYPE_SELL
            type2 = mt5.ORDER_TYPE_BUY
        else:
            type1 = mt5.ORDER_TYPE_BUY
            type2 = mt5.ORDER_TYPE_SELL
        
        success1 = self._send_order(stock1, pos_info['shares1'], type1, price1)
        success2 = self._send_order(stock2, pos_info['shares2'], type2, price2)
        
        if success1 and success2:
            # Calcular P&L
            if pos_info['signal'] == 1:
                pnl1 = (price1 - pos_info['entry_price1']) * pos_info['shares1']
                pnl2 = (pos_info['entry_price2'] - price2) * pos_info['shares2']
            else:
                pnl1 = (pos_info['entry_price1'] - price1) * pos_info['shares1']
                pnl2 = (price2 - pos_info['entry_price2']) * pos_info['shares2']
            
            total_pnl = pnl1 + pnl2
            
            logger.info(
                f"Closed {pair_id} | P&L Stock1: ${pnl1:.2f} | "
                f"P&L Stock2: ${pnl2:.2f} | Total: ${total_pnl:.2f}"
            )
            
            # Eliminar de posiciones activas
            del self.positions[pair_id]
            
            return True
        else:
            logger.error(f"Failed to close position completely: {pair_id}")
            return False
    
    def _send_order(
        self,
        symbol: str,
        volume: float,
        order_type: int,
        price: float
    ) -> bool:
        """Enviar orden a MT5"""
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(volume),
            "type": order_type,
            "price": price,
            "deviation": 20,
            "magic": 234000,
            "comment": "pairs_trading",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        
        if result is None:
            logger.error(f"Order send failed: {mt5.last_error()}")
            return False
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Order failed: {result.retcode} - {result.comment}")
            return False
        
        logger.info(
            f"Order executed: {symbol} | "
            f"{'BUY' if order_type == mt5.ORDER_TYPE_BUY else 'SELL'} | "
            f"{volume} shares @ ${price:.2f}"
        )
        
        return True
    
    def get_open_positions(self) -> List[Dict]:
        """Obtener lista de posiciones abiertas"""
        return list(self.positions.values())


# =============================================================================
# SISTEMA PRINCIPAL
# =============================================================================

class PairsTradingSystem:
    """Sistema principal de pairs trading automatizado"""
    
    def __init__(self):
        self.mt5 = MT5Connection()
        self.data_manager = DataManager(self.mt5)
        self.position_manager = PositionManager(self.mt5)
        
        self.active_pairs = []  # Lista de estrategias activas
        self.last_rebalance = None
        
        # Estado
        self.state_file = Config.STATE_DIR / "system_state.json"
        self.load_state()
    
    def initialize(self) -> bool:
        """Inicializar el sistema"""
        logger.info("="*80)
        logger.info("INITIALIZING PAIRS TRADING SYSTEM")
        logger.info("="*80)
        
        if not self.mt5.connect():
            logger.error("Failed to connect to MT5")
            return False
        
        logger.info("System initialized successfully")
        return True
    
    def rebalance_pairs(self):
        """Rebalancear pares (seleccionar nuevos pares)"""
        logger.info("="*80)
        logger.info("REBALANCING PAIRS")
        logger.info("="*80)
        
        # Cerrar todas las posiciones existentes
        self.close_all_positions()
        
        # Descargar datos históricos
        stocks = self.data_manager.get_us_stocks()
        
        if not stocks:
            logger.error("No stocks found")
            return
        
        # Descargar datos de formación + trading
        total_bars = Config.FORMATION_PERIOD + Config.TRADING_PERIOD
        prices = self.data_manager.download_historical_data(stocks, total_bars)
        
        if prices.empty:
            logger.error("Failed to download historical data")
            return
        
        # Guardar datos
        self.data_manager.save_data(prices, f"prices_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
        
        # Seleccionar mejores pares
        best_pairs = PairSelector.find_best_pairs(
            prices,
            Config.FORMATION_PERIOD,
            Config.NUM_PAIRS,
            Config.MIN_CORRELATION
        )
        
        if not best_pairs:
            logger.error("No valid pairs found")
            return
        
        # Crear estrategias para cada par
        self.active_pairs = []
        
        for stock1, stock2, distance in best_pairs:
            strategy = PairsStrategy(
                stock1,
                stock2,
                Config.FORMATION_PERIOD,
                Config.ENTRY_ZSCORE,
                Config.EXIT_ZSCORE,
                Config.STOP_LOSS_ZSCORE
            )
            
            # Ajustar parámetros con datos históricos
            strategy.fit(prices)
            
            self.active_pairs.append(strategy)
        
        self.last_rebalance = datetime.now(pytz.UTC)
        self.save_state()
        
        logger.info(f"Rebalanced {len(self.active_pairs)} pairs")
    
    def check_signals(self):
        """Verificar señales de trading para todos los pares"""
        if not self.active_pairs:
            logger.warning("No active pairs to check")
            return
        
        account = self.mt5.get_account_info()
        if account is None:
            logger.error("Could not get account info")
            return
        
        capital = account.balance
        risk_per_pair = capital * Config.RISK_PER_PAIR
        
        for strategy in self.active_pairs:
            try:
                # Obtener precios actuales
                price1 = self._get_current_price(strategy.stock1)
                price2 = self._get_current_price(strategy.stock2)
                
                if price1 is None or price2 is None:
                    continue
                
                # Calcular Z-Score
                zscore = strategy.calculate_zscore(price1, price2)
                
                # Generar señal
                signal = strategy.generate_signal(price1, price2)
                
                pair_id = f"{strategy.stock1}_{strategy.stock2}"
                
                # Abrir posición
                if signal in [1, -1] and strategy.current_position is None:
                    logger.info(
                        f"SIGNAL: {pair_id} | Z-Score: {zscore:.3f} | "
                        f"Signal: {'LONG' if signal == 1 else 'SHORT'}"
                    )
                    
                    success = self.position_manager.open_pair_position(
                        strategy.stock1,
                        strategy.stock2,
                        signal,
                        price1,
                        price2,
                        risk_per_pair
                    )
                    
                    if success:
                        strategy.current_position = 'long' if signal == 1 else 'short'
                        strategy.entry_price1 = price1
                        strategy.entry_price2 = price2
                
                # Cerrar posición
                elif signal == 0 and strategy.current_position is not None:
                    logger.info(
                        f"EXIT: {pair_id} | Z-Score: {zscore:.3f}"
                    )
                    
                    success = self.position_manager.close_pair_position(
                        strategy.stock1,
                        strategy.stock2,
                        price1,
                        price2
                    )
                    
                    if success:
                        strategy.current_position = None
                
            except Exception as e:
                logger.error(f"Error checking signals for {strategy.stock1}/{strategy.stock2}: {e}")
    
    def close_all_positions(self):
        """Cerrar todas las posiciones abiertas"""
        logger.info("Closing all positions...")
        
        for strategy in self.active_pairs:
            if strategy.current_position is not None:
                price1 = self._get_current_price(strategy.stock1)
                price2 = self._get_current_price(strategy.stock2)
                
                if price1 and price2:
                    self.position_manager.close_pair_position(
                        strategy.stock1,
                        strategy.stock2,
                        price1,
                        price2
                    )
                    strategy.current_position = None
    
    def _get_current_price(self, symbol: str) -> Optional[float]:
        """Obtener precio actual de un símbolo"""
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            logger.warning(f"Could not get tick for {symbol}")
            return None
        
        # Usar precio bid para simplificar
        return tick.bid
    
    def should_rebalance(self) -> bool:
        """Verificar si es momento de rebalancear"""
        if self.last_rebalance is None:
            return True
        
        now = datetime.now(pytz.UTC)
        days_since_rebalance = (now - self.last_rebalance).days
        
        # Rebalancear cada X días a una hora específica
        if days_since_rebalance >= Config.REBALANCE_DAYS:
            if now.hour == Config.REBALANCE_HOUR:
                return True
        
        return False
    
    def run(self, check_interval: int = 300):
        """
        Ejecutar el sistema en loop continuo
        
        Args:
            check_interval: Intervalo en segundos entre verificaciones
        """
        logger.info("="*80)
        logger.info("STARTING PAIRS TRADING SYSTEM")
        logger.info("="*80)
        
        try:
            while True:
                # Verificar si necesita rebalancear
                if self.should_rebalance():
                    self.rebalance_pairs()
                
                # Verificar señales
                self.check_signals()
                
                # Guardar estado
                self.save_state()
                
                # Esperar
                logger.info(f"Waiting {check_interval} seconds...")
                time.sleep(check_interval)
                
        except KeyboardInterrupt:
            logger.info("System interrupted by user")
            self.shutdown()
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            self.shutdown()
    
    def save_state(self):
        """Guardar estado del sistema"""
        state = {
            'last_rebalance': self.last_rebalance.isoformat() if self.last_rebalance else None,
            'active_pairs': [
                {
                    'stock1': s.stock1,
                    'stock2': s.stock2,
                    'current_position': s.current_position
                }
                for s in self.active_pairs
            ],
            'open_positions': self.position_manager.get_open_positions()
        }
        
        with open(self.state_file, 'w') as f:
            json.dump(state, f, indent=2, default=str)
    
    def load_state(self):
        """Cargar estado del sistema"""
        if not self.state_file.exists():
            return
        
        try:
            with open(self.state_file, 'r') as f:
                state = json.load(f)
            
            if state.get('last_rebalance'):
                self.last_rebalance = datetime.fromisoformat(state['last_rebalance'])
            
            logger.info("State loaded successfully")
        except Exception as e:
            logger.error(f"Error loading state: {e}")
    
    def shutdown(self):
        """Apagar el sistema de forma limpia"""
        logger.info("="*80)
        logger.info("SHUTTING DOWN SYSTEM")
        logger.info("="*80)
        
        self.close_all_positions()
        self.save_state()
        self.mt5.disconnect()
        
        logger.info("System shutdown complete")


# =============================================================================
# PUNTO DE ENTRADA
# =============================================================================

def main():
    """Función principal"""
    system = PairsTradingSystem()
    
    if not system.initialize():
        logger.error("Failed to initialize system")
        return
    
    # Rebalancear inmediatamente en el primer arranque
    if system.last_rebalance is None:
        system.rebalance_pairs()
    
    # Ejecutar sistema
    system.run(check_interval=300)  # Verificar cada 5 minutos


if __name__ == "__main__":
    main()
