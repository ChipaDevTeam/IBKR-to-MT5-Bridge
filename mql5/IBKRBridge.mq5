//+------------------------------------------------------------------+
//| IBKRBridge.mq5 - mirrors MT5 deals to IBKR via the Python bridge |
//| https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge               |
//| License: Apache-2.0                                              |
//|                                                                  |
//| STATUS: written against the MQL5 reference but NOT yet compiled |
//| or tested inside MetaTrader. Compile in MetaEditor, run on a     |
//| demo account against the bridge's "sim" mode first.              |
//+------------------------------------------------------------------+
#property copyright "ChipaDevTeam"
#property link      "https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge"
#property version   "0.10"
#property strict

input string InpHost        = "127.0.0.1";  // Bridge host
input int    InpPort        = 9000;         // Bridge port
input string InpToken       = "";           // Auth token (must match config)
input bool   InpMirror      = true;         // Mirror every deal on this account
input long   InpMagicFilter = -1;           // Only mirror this magic (-1 = all)
input double InpLotMult     = 1.0;          // Multiply lots before sending
input string InpStripSuffix = "";           // Suffix to strip from symbols, e.g. ".m"
input bool   InpSendSLTP    = false;        // Send SL/TP with entries (see docs/ea-reference.md: orphan risk)
input int    InpTimerMs     = 250;          // Socket poll interval
input int    InpPingSecs    = 15;           // Heartbeat period (0 = off)

int      g_sock      = INVALID_HANDLE;
string   g_rx        = "";
datetime g_lastPing  = 0;
datetime g_nextRetry = 0;

//--- forward declarations ---------------------------------------------
void Disconnect();
void OnBridgeMessage(const string line);

//--- helpers ------------------------------------------------------
string JsonEscape(const string s)
  {
   string o = s;
   StringReplace(o, "\\", "\\\\");
   StringReplace(o, "\"", "\\\"");
   return o;
  }

string BridgeSymbol(const string sym)
  {
   if(InpStripSuffix != "" && StringLen(sym) > StringLen(InpStripSuffix) &&
      StringSubstr(sym, StringLen(sym) - StringLen(InpStripSuffix)) == InpStripSuffix)
      return StringSubstr(sym, 0, StringLen(sym) - StringLen(InpStripSuffix));
   return sym;
  }

bool SendLine(const string line)
  {
   if(g_sock == INVALID_HANDLE)
      return false;
   uchar data[];
   int n = StringToCharArray(line + "\n", data, 0, WHOLE_ARRAY, CP_UTF8) - 1; // drop NUL
   if(n <= 0)
      return false;
   if(SocketSend(g_sock, data, n) != n)
     {
      Print("IBKRBridge: send failed, closing socket (err ", GetLastError(), ")");
      Disconnect();
      return false;
     }
   return true;
  }

void Disconnect()
  {
   if(g_sock != INVALID_HANDLE)
      SocketClose(g_sock);
   g_sock = INVALID_HANDLE;
   g_rx   = "";
  }

bool Connect()
  {
   Disconnect();
   g_sock = SocketCreate();
   if(g_sock == INVALID_HANDLE)
     { Print("IBKRBridge: SocketCreate failed ", GetLastError()); return false; }
   if(!SocketConnect(g_sock, InpHost, InpPort, 1000))
     {
      Print("IBKRBridge: cannot connect to ", InpHost, ":", InpPort,
            " (add the address under Tools > Options > Expert Advisors > Allow WebRequest)");
      Disconnect();
      return false;
     }
   string hello = StringFormat("{\"type\":\"hello\",\"token\":\"%s\",\"client\":\"mt5-ea\",\"account\":%I64d}",
                               JsonEscape(InpToken), AccountInfoInteger(ACCOUNT_LOGIN));
   if(!SendLine(hello))
      return false;
   Print("IBKRBridge: connected to ", InpHost, ":", InpPort);
   return true;
  }

void PumpSocket()
  {
   if(g_sock == INVALID_HANDLE)
      return;
   uint avail = SocketIsReadable(g_sock);
   while(avail > 0)
     {
      uchar buf[];
      ArrayResize(buf, (int)avail);
      int got = SocketRead(g_sock, buf, avail, 100);
      if(got <= 0)
         break;
      g_rx += CharArrayToString(buf, 0, got, CP_UTF8);
      avail = SocketIsReadable(g_sock);
     }
   if(!SocketIsConnected(g_sock))
     { Print("IBKRBridge: connection closed by bridge"); Disconnect(); return; }
   int nl;
   while((nl = StringFind(g_rx, "\n")) >= 0)
     {
      string line = StringSubstr(g_rx, 0, nl);
      g_rx = StringSubstr(g_rx, nl + 1);
      if(StringLen(line) > 0)
         OnBridgeMessage(line);
     }
  }

void OnBridgeMessage(const string line)
  {
   // Keep it simple: log everything. Rejects are surfaced loudly.
   if(StringFind(line, "\"type\":\"reject\"") >= 0)
      Alert("IBKRBridge REJECT: ", line);
   else
      Print("IBKRBridge <- ", line);
  }

//--- sending orders ---------------------------------------------------
void SendOrder(const string id, const string action, const string symbol,
               const double lots, const double sl, const double tp)
  {
   string j = StringFormat("{\"type\":\"order\",\"id\":\"%s\",\"action\":\"%s\",\"symbol\":\"%s\"",
                           JsonEscape(id), action, JsonEscape(BridgeSymbol(symbol)));
   if(lots > 0)
      j += StringFormat(",\"qty\":%s", DoubleToString(lots * InpLotMult, 8));
   if(InpSendSLTP && sl > 0)
      j += ",\"sl\":" + DoubleToString(sl, 8);
   if(InpSendSLTP && tp > 0)
      j += ",\"tp\":" + DoubleToString(tp, 8);
   j += "}";
   if(!SendLine(j))
      Print("IBKRBridge: NOT SENT (disconnected): ", j);
   else
      Print("IBKRBridge -> ", j);
  }

//--- MT5 events -----------------------------------------------------------
int OnInit()
  {
   EventSetMillisecondTimer(InpTimerMs);
   Connect();
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   Disconnect();
  }

void OnTimer()
  {
   if(g_sock == INVALID_HANDLE)
     {
      if(TimeLocal() >= g_nextRetry)
        {
         if(!Connect())
            g_nextRetry = TimeLocal() + 5;
        }
      return;
     }
   PumpSocket();
   if(InpPingSecs > 0 && TimeLocal() - g_lastPing >= InpPingSecs)
     {
      g_lastPing = TimeLocal();
      SendLine("{\"type\":\"ping\"}");
     }
  }

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
  {
   if(!InpMirror || trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   if(!HistoryDealSelect(trans.deal))
      return;

   long   dealType = HistoryDealGetInteger(trans.deal, DEAL_TYPE);
   long   entry    = HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   long   magic    = HistoryDealGetInteger(trans.deal, DEAL_MAGIC);
   string symbol   = HistoryDealGetString(trans.deal, DEAL_SYMBOL);
   double volume   = HistoryDealGetDouble(trans.deal, DEAL_VOLUME);

   if(dealType != DEAL_TYPE_BUY && dealType != DEAL_TYPE_SELL)
      return;                                   // ignore balance, credit, etc.
   if(InpMagicFilter >= 0 && magic != InpMagicFilter)
      return;

   // Deal ticket + login makes the id globally unique and naturally idempotent.
   string id = StringFormat("mt5-%I64d-%I64u", AccountInfoInteger(ACCOUNT_LOGIN), trans.deal);

   // A deal's type is the REAL executed direction: closing a long is a SELL deal, closing a
   // short is a BUY deal, and a reversal (INOUT) is one deal for the full volume. Mirroring
   // every deal as its own BUY/SELL therefore reproduces the same NET exposure on IBKR for
   // netting and hedging accounts alike. SL/TP are only attached to opening deals.
   double sl = 0, tp = 0;
   if(entry == DEAL_ENTRY_IN && PositionSelect(symbol))
     { sl = PositionGetDouble(POSITION_SL); tp = PositionGetDouble(POSITION_TP); }
   SendOrder(id, dealType == DEAL_TYPE_BUY ? "BUY" : "SELL", symbol, volume, sl, tp);
  }
