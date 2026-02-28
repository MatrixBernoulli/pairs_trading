"""
Script de Backtesting para Pairs Trading de Acciones

Este script permite:
1. Simular el sistema completo con datos históricos
2. Evaluar performance sin arriesgar capital real
3. Optimizar parámetros
4. Generar reportes detallados
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
import json


class PairsBacktest:
    """Backtesting para estrategia de pairs trading"""
    
    def __init__(
        self,
        prices: pd.DataFrame,
        formation_period: int = 336,  # 14 días × 24 horas
        trading_period: int = 168,    # 7 días × 24 horas
        num_pairs: int = 5,
        entry_zscore: float = 2.0,
        exit_zscore: float = 0.5,
        stop_loss_zscore: float = 3.0,
        initial_capital: float = 100000,
        risk_per_pair: float = 0.02
    ):
        self.prices = prices
        self.formation_period = formation_period
        self.trading_period = trading_period
        self.num_pairs = num_pairs
        self.entry_zscore = entry_zscore
        self.exit_zscore = exit_zscore
        self.stop_loss_zscore = stop_loss_zscore
        self.initial_capital = initial_capital
        self.risk_per_pair = risk_per_pair
        
        # Resultados
        self.trades = []
        self.equity_curve = [initial_capital]
        self.capital = initial_capital
    
    def find_best_pairs(self, formation_data: pd.DataFrame) -> List[Tuple[str, str]]:
        """Encontrar mejores pares basados en distancia"""
        symbols = formation_data.columns.tolist()
        n = len(symbols)
        
        pair_distances = []
        
        for i in range(n):
            for j in range(i + 1, n):
                stock1 = symbols[i]
                stock2 = symbols[j]
                
                s1_prices = formation_data[stock1].values
                s2_prices = formation_data[stock2].values
                
                # Verificar correlación
                corr = np.corrcoef(s1_prices, s2_prices)[0, 1]
                
                if abs(corr) < 0.70:
                    continue
                
                # Calcular distancia
                distance = np.sum((s1_prices - s2_prices) ** 2)
                
                pair_distances.append((stock1, stock2, distance, corr))
        
        if not pair_distances:
            return []
        
        # Ordenar y seleccionar
        pair_distances.sort(key=lambda x: x[2])
        
        best_pairs = []
        used_stocks = set()
        
        for stock1, stock2, dist, corr in pair_distances:
            if stock1 in used_stocks or stock2 in used_stocks:
                continue
            
            best_pairs.append((stock1, stock2))
            used_stocks.add(stock1)
            used_stocks.add(stock2)
            
            if len(best_pairs) >= self.num_pairs:
                break
        
        return best_pairs
    
    def calculate_spread_stats(
        self, 
        formation_data: pd.DataFrame,
        stock1: str,
        stock2: str
    ) -> Tuple[float, float]:
        """Calcular estadísticas del spread"""
        spread = formation_data[stock1] - formation_data[stock2]
        return spread.mean(), spread.std()
    
    def run_backtest(self) -> Dict:
        """Ejecutar backtest completo"""
        print("="*80)
        print("RUNNING BACKTEST")
        print("="*80)
        
        total_bars = len(self.prices)
        window_size = self.formation_period + self.trading_period
        
        if total_bars < window_size:
            print(f"ERROR: Not enough data. Need {window_size}, have {total_bars}")
            return {}
        
        # Iterar sobre ventanas
        num_windows = (total_bars - self.formation_period) // self.trading_period
        
        print(f"Total bars: {total_bars}")
        print(f"Number of trading windows: {num_windows}")
        
        for window_idx in range(num_windows):
            start_idx = window_idx * self.trading_period
            formation_end = start_idx + self.formation_period
            trading_end = min(formation_end + self.trading_period, total_bars)
            
            print(f"\n--- Window {window_idx + 1}/{num_windows} ---")
            
            # Datos de formación
            formation_data = self.prices.iloc[start_idx:formation_end]
            
            # Datos de trading
            trading_data = self.prices.iloc[formation_end:trading_end]
            
            if len(trading_data) == 0:
                continue
            
            # Seleccionar pares
            best_pairs = self.find_best_pairs(formation_data)
            
            if not best_pairs:
                print("No valid pairs found")
                continue
            
            print(f"Selected {len(best_pairs)} pairs")
            
            # Calcular estadísticas para cada par
            pair_stats = {}
            for stock1, stock2 in best_pairs:
                mean, std = self.calculate_spread_stats(formation_data, stock1, stock2)
                pair_stats[(stock1, stock2)] = {'mean': mean, 'std': std}
                print(f"  {stock1}/{stock2}: mean={mean:.2f}, std={std:.2f}")
            
            # Simular trading
            self._simulate_trading_period(
                trading_data,
                best_pairs,
                pair_stats
            )
        
        # Calcular métricas
        results = self._calculate_metrics()
        
        return results
    
    def _simulate_trading_period(
        self,
        trading_data: pd.DataFrame,
        pairs: List[Tuple[str, str]],
        pair_stats: Dict
    ):
        """Simular período de trading"""
        # Estado de posiciones
        positions = {pair: None for pair in pairs}  # None, 'long', 'short'
        entry_prices = {pair: None for pair in pairs}
        
        for idx, (timestamp, row) in enumerate(trading_data.iterrows()):
            for stock1, stock2 in pairs:
                if stock1 not in row or stock2 not in row:
                    continue
                
                if pd.isna(row[stock1]) or pd.isna(row[stock2]):
                    continue
                
                price1 = row[stock1]
                price2 = row[stock2]
                
                # Calcular Z-Score
                spread = price1 - price2
                mean = pair_stats[(stock1, stock2)]['mean']
                std = pair_stats[(stock1, stock2)]['std']
                
                if std == 0:
                    continue
                
                zscore = (spread - mean) / std
                
                current_position = positions[(stock1, stock2)]
                
                # Sin posición - buscar entrada
                if current_position is None:
                    if zscore <= -self.entry_zscore:
                        # Long
                        positions[(stock1, stock2)] = 'long'
                        entry_prices[(stock1, stock2)] = (price1, price2)
                        
                        print(f"  {timestamp} | LONG {stock1}/{stock2} @ {price1:.2f}/{price2:.2f} | Z={zscore:.3f}")
                    
                    elif zscore >= self.entry_zscore:
                        # Short
                        positions[(stock1, stock2)] = 'short'
                        entry_prices[(stock1, stock2)] = (price1, price2)
                        
                        print(f"  {timestamp} | SHORT {stock1}/{stock2} @ {price1:.2f}/{price2:.2f} | Z={zscore:.3f}")
                
                # Con posición - buscar salida
                else:
                    exit_signal = False
                    exit_reason = ""
                    
                    # Salida normal
                    if abs(zscore) <= self.exit_zscore:
                        exit_signal = True
                        exit_reason = "EXIT"
                    
                    # Stop loss
                    elif abs(zscore) >= self.stop_loss_zscore:
                        exit_signal = True
                        exit_reason = "STOP_LOSS"
                    
                    if exit_signal:
                        entry_price1, entry_price2 = entry_prices[(stock1, stock2)]
                        
                        # Calcular P&L
                        if current_position == 'long':
                            pnl1 = (price1 - entry_price1)
                            pnl2 = (entry_price2 - price2)
                        else:  # short
                            pnl1 = (entry_price1 - price1)
                            pnl2 = (price2 - entry_price2)
                        
                        # Calcular shares
                        risk_amount = self.capital * self.risk_per_pair / 2
                        shares1 = int(risk_amount / entry_price1)
                        shares2 = int(risk_amount / entry_price2)
                        
                        total_pnl = (pnl1 * shares1) + (pnl2 * shares2)
                        
                        self.capital += total_pnl
                        self.equity_curve.append(self.capital)
                        
                        # Registrar trade
                        self.trades.append({
                            'timestamp': timestamp,
                            'pair': f"{stock1}/{stock2}",
                            'position': current_position,
                            'entry_price1': entry_price1,
                            'entry_price2': entry_price2,
                            'exit_price1': price1,
                            'exit_price2': price2,
                            'shares1': shares1,
                            'shares2': shares2,
                            'pnl': total_pnl,
                            'exit_reason': exit_reason,
                            'zscore': zscore
                        })
                        
                        print(f"  {timestamp} | CLOSE {stock1}/{stock2} @ {price1:.2f}/{price2:.2f} | P&L: ${total_pnl:.2f} | {exit_reason}")
                        
                        # Reset
                        positions[(stock1, stock2)] = None
                        entry_prices[(stock1, stock2)] = None
    
    def _calculate_metrics(self) -> Dict:
        """Calcular métricas de performance"""
        if not self.trades:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0,
                'total_return': 0,
                'sharpe_ratio': 0,
                'max_drawdown': 0
            }
        
        df_trades = pd.DataFrame(self.trades)
        
        winning_trades = len(df_trades[df_trades['pnl'] > 0])
        losing_trades = len(df_trades[df_trades['pnl'] < 0])
        
        total_return = ((self.capital - self.initial_capital) / self.initial_capital) * 100
        
        # Sharpe Ratio
        returns = pd.Series([t['pnl'] for t in self.trades])
        sharpe = (returns.mean() / returns.std()) * np.sqrt(252) if returns.std() > 0 else 0
        
        # Max Drawdown
        equity = pd.Series(self.equity_curve)
        running_max = equity.expanding().max()
        drawdown = (equity - running_max) / running_max
        max_drawdown = drawdown.min() * 100
        
        results = {
            'initial_capital': self.initial_capital,
            'final_capital': self.capital,
            'total_return': total_return,
            'total_trades': len(self.trades),
            'winning_trades': winning_trades,
            'losing_trades': losing_trades,
            'win_rate': (winning_trades / len(self.trades)) * 100,
            'avg_win': df_trades[df_trades['pnl'] > 0]['pnl'].mean() if winning_trades > 0 else 0,
            'avg_loss': df_trades[df_trades['pnl'] < 0]['pnl'].mean() if losing_trades > 0 else 0,
            'sharpe_ratio': sharpe,
            'max_drawdown': max_drawdown,
            'profit_factor': abs(df_trades[df_trades['pnl'] > 0]['pnl'].sum() / 
                                 df_trades[df_trades['pnl'] < 0]['pnl'].sum()) if losing_trades > 0 else float('inf')
        }
        
        return results
    
    def print_results(self, results: Dict):
        """Imprimir resultados"""
        print("\n" + "="*80)
        print("BACKTEST RESULTS")
        print("="*80)
        
        print(f"\nCapital:")
        print(f"  Initial: ${results['initial_capital']:,.2f}")
        print(f"  Final: ${results['final_capital']:,.2f}")
        print(f"  Return: {results['total_return']:.2f}%")
        
        print(f"\nTrades:")
        print(f"  Total: {results['total_trades']}")
        print(f"  Winning: {results['winning_trades']}")
        print(f"  Losing: {results['losing_trades']}")
        print(f"  Win Rate: {results['win_rate']:.2f}%")
        
        print(f"\nP&L:")
        print(f"  Avg Win: ${results['avg_win']:.2f}")
        print(f"  Avg Loss: ${results['avg_loss']:.2f}")
        print(f"  Profit Factor: {results['profit_factor']:.2f}")
        
        print(f"\nRisk Metrics:")
        print(f"  Sharpe Ratio: {results['sharpe_ratio']:.2f}")
        print(f"  Max Drawdown: {results['max_drawdown']:.2f}%")
        
        print("="*80)
    
    def plot_results(self):
        """Graficar resultados"""
        fig, axes = plt.subplots(2, 1, figsize=(14, 10))
        
        # Equity curve
        ax1 = axes[0]
        ax1.plot(self.equity_curve, linewidth=2, color='green')
        ax1.axhline(y=self.initial_capital, color='gray', linestyle='--', label='Initial Capital')
        ax1.set_title('Equity Curve', fontsize=14, fontweight='bold')
        ax1.set_xlabel('Trade #')
        ax1.set_ylabel('Capital ($)')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # Trade P&L
        ax2 = axes[1]
        if self.trades:
            pnls = [t['pnl'] for t in self.trades]
            colors = ['green' if p > 0 else 'red' for p in pnls]
            ax2.bar(range(len(pnls)), pnls, color=colors, alpha=0.7)
            ax2.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
            ax2.set_title('Trade P&L', fontsize=14, fontweight='bold')
            ax2.set_xlabel('Trade #')
            ax2.set_ylabel('P&L ($)')
            ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig('backtest_results.png', dpi=150)
        print("\nChart saved as 'backtest_results.png'")
        plt.show()


# =============================================================================
# EJEMPLO DE USO
# =============================================================================

if __name__ == "__main__":
    print("Pairs Trading Backtest - Example Usage")
    print("="*80)
    
    # 1. Cargar datos (ejemplo con datos sintéticos)
    print("\n1. Loading data...")
    
    # Normalmente cargarías: prices = pd.read_csv('all_us_symbols_D1_close.csv')
    # Para el ejemplo, generamos datos sintéticos:
    
    dates = pd.date_range('2025-01-01', '2025-12-31', freq='H')
    n_stocks = 50
    
    np.random.seed(42)
    data = {}
    
    for i in range(n_stocks):
        # Generar precios con tendencia y ruido
        trend = np.linspace(100, 150, len(dates))
        noise = np.random.randn(len(dates)) * 5
        prices_stock = trend + noise
        data[f'STOCK{i}'] = prices_stock
    
    prices = pd.DataFrame(data, index=dates)
    
    print(f"Loaded {len(prices)} bars, {len(prices.columns)} stocks")
    
    # 2. Configurar backtest
    print("\n2. Configuring backtest...")
    
    backtest = PairsBacktest(
        prices=prices,
        formation_period=336,  # 14 días × 24 horas
        trading_period=168,    # 7 días × 24 horas
        num_pairs=5,
        entry_zscore=2.0,
        exit_zscore=0.5,
        stop_loss_zscore=3.0,
        initial_capital=100000,
        risk_per_pair=0.02
    )
    
    # 3. Ejecutar backtest
    print("\n3. Running backtest...")
    
    results = backtest.run_backtest()
    
    # 4. Mostrar resultados
    print("\n4. Results...")
    
    if results:
        backtest.print_results(results)
        
        # 5. Graficar
        print("\n5. Plotting...")
        backtest.plot_results()
    else:
        print("ERROR: Backtest failed to produce results")
