/*
 * Wireless Network Performance Comparison — IEEE 802.15.4 WPAN & Industrial IoT Simulation
 * Shared Physical Layer: Official NS-3.45 LrWpanPhy (2.4 GHz O-QPSK, 250 kbps, SingleModelSpectrumChannel)
 * Supported Protocols:
 *   - zigbee       : IEEE 802.15.4 Unslotted CSMA/CA + Official Zigbee PRO NWK Layer
 *   - sixlowpan    : IEEE 802.15.4 Unslotted CSMA/CA + IETF 6LoWPAN + IPv6/UDP
 *   - wirelesshart : IEC 62591 / IEEE 802.15.4e TSCH (10 ms Deterministic TDMA + 16-Channel FHSS)
 */

#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/internet-module.h"
#include "ns3/lr-wpan-module.h"
#include "ns3/mobility-module.h"
#include "ns3/netanim-module.h"
#include "ns3/propagation-module.h"
#include "ns3/sixlowpan-module.h"
#include "ns3/spectrum-module.h"
#include "ns3/zigbee-module.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;
using namespace ns3::lrwpan;
using namespace ns3::zigbee;

NS_LOG_COMPONENT_DEFINE("IiotWpanBenchmark");

class BenchSeqTsHeader : public Header
{
  public:
    BenchSeqTsHeader() = default;
    void SetNodeId(uint16_t nodeId) { m_nodeId = nodeId; }
    uint16_t GetNodeId() const { return m_nodeId; }
    void SetSeq(uint32_t seq) { m_seq = seq; }
    uint32_t GetSeq() const { return m_seq; }
    void SetTxTimeNs(uint64_t ns) { m_txTimeNs = ns; }
    uint64_t GetTxTimeNs() const { return m_txTimeNs; }

    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::BenchSeqTsHeader")
                                .SetParent<Header>()
                                .AddConstructor<BenchSeqTsHeader>();
        return tid;
    }
    TypeId GetInstanceTypeId() const override { return GetTypeId(); }
    uint32_t GetSerializedSize() const override { return 14; }
    void Serialize(Buffer::Iterator start) const override
    {
        start.WriteHtonU16(m_nodeId);
        start.WriteHtonU32(m_seq);
        start.WriteHtonU64(m_txTimeNs);
    }
    uint32_t Deserialize(Buffer::Iterator start) override
    {
        m_nodeId = start.ReadNtohU16();
        m_seq = start.ReadNtohU32();
        m_txTimeNs = start.ReadNtohU64();
        return 14;
    }
    void Print(std::ostream& os) const override
    {
        os << "node=" << m_nodeId << " seq=" << m_seq << " txNs=" << m_txTimeNs;
    }

  private:
    uint16_t m_nodeId{0};
    uint32_t m_seq{0};
    uint64_t m_txTimeNs{0};
};

struct IiotMetrics
{
    uint64_t txPackets{0};
    uint64_t rxPackets{0};
    uint64_t rxAppBytes{0};
    std::vector<double> delaysMs;
    std::vector<double> jittersMs;
    std::map<uint16_t, double> lastDelayByNode;
    std::set<uint64_t> seenKeys;
    double txAirTimeSec{0.0};
    double rxAirTimeSec{0.0};
    double firstTrafficSec{0.0};
    double lastTrafficSec{0.0};
};

static IiotMetrics g_metrics;

static void
RecordReceivedPacket(uint16_t nodeId, uint32_t seq, uint32_t appPayloadBytes, uint64_t txTimeNs)
{
    // seq == 0 is reserved for Zigbee route-discovery warmup probes
    if (seq == 0)
    {
        return;
    }
    uint64_t key = (static_cast<uint64_t>(nodeId) << 32) | static_cast<uint64_t>(seq);
    if (g_metrics.seenKeys.find(key) != g_metrics.seenKeys.end())
    {
        return; // Deduplicate MAC retransmissions
    }
    g_metrics.seenKeys.insert(key);

    double nowNs = static_cast<double>(Simulator::Now().GetNanoSeconds());
    double delayMs = std::max(0.0, (nowNs - static_cast<double>(txTimeNs)) / 1e6);
    g_metrics.rxPackets++;
    g_metrics.rxAppBytes += appPayloadBytes;
    g_metrics.delaysMs.push_back(delayMs);

    auto it = g_metrics.lastDelayByNode.find(nodeId);
    if (it != g_metrics.lastDelayByNode.end())
    {
        g_metrics.jittersMs.push_back(std::abs(delayMs - it->second));
    }
    g_metrics.lastDelayByNode[nodeId] = delayMs;
}

static void
OnPhyTxBegin(Ptr<const Packet> p)
{
    double airSec = ((p->GetSize() + 6.0) * 8.0) / 250000.0;
    g_metrics.txAirTimeSec += airSec;
}

static void
OnPhyRxEnd(Ptr<const Packet> p, double lqi)
{
    double airSec = ((p->GetSize() + 6.0) * 8.0) / 250000.0;
    g_metrics.rxAirTimeSec += airSec;
}

// ---------- Zigbee state & callbacks ----------
struct ZigbeeController
{
    Ptr<ZigbeeStack> coord;
    std::vector<Ptr<ZigbeeStack>> sensors;
    uint32_t joinIdx{0};
    uint32_t payloadBytes{40};
    double intervalSec{0.5};
    double stopSec{25.0};
    bool trafficStarted{false};
    Ptr<WaveformGenerator> wf;
    Ptr<ExponentialRandomVariable> expRng;
};

static ZigbeeController g_zb;

static std::string
MakeExtAddr(uint32_t idx1)
{
    char buf[64];
    std::snprintf(buf, sizeof(buf), "00:00:00:00:00:00:01:%02x", idx1 & 0xFFU);
    return std::string(buf);
}

static void
ZigbeeDataIndication(Ptr<ZigbeeStack> stack, NldeDataIndicationParams params, Ptr<Packet> p)
{
    if (p->GetSize() < 14)
    {
        return;
    }
    BenchSeqTsHeader hdr;
    Ptr<Packet> copy = p->Copy();
    copy->RemoveHeader(hdr);
    RecordReceivedPacket(hdr.GetNodeId(), hdr.GetSeq(), p->GetSize(), hdr.GetTxTimeNs());
}

static void
SendZigbeeProbe(uint32_t idx)
{
    Ptr<ZigbeeStack> s = g_zb.sensors[idx];
    if (s->GetNwk()->GetNetworkAddress() == Mac16Address("FF:FF"))
    {
        return;
    }
    uint32_t pad = (g_zb.payloadBytes > 14) ? (g_zb.payloadBytes - 14) : 0;
    Ptr<Packet> p = Create<Packet>(pad);
    BenchSeqTsHeader hdr;
    hdr.SetNodeId(static_cast<uint16_t>(idx + 1));
    hdr.SetSeq(0); // Warmup route discovery probe
    hdr.SetTxTimeNs(Simulator::Now().GetNanoSeconds());
    p->AddHeader(hdr);

    NldeDataRequestParams req;
    req.m_dstAddrMode = UCST_BCST;
    req.m_dstAddr = g_zb.coord->GetNwk()->GetNetworkAddress();
    req.m_nsduHandle = 0;
    req.m_discoverRoute = ENABLE_ROUTE_DISCOVERY;
    s->GetNwk()->NldeDataRequest(req, p);
}

static void
SendZigbeePeriodic(uint32_t idx, uint32_t seq)
{
    if (Simulator::Now().GetSeconds() >= g_zb.stopSec)
    {
        return;
    }
    Ptr<ZigbeeStack> s = g_zb.sensors[idx];
    if (s->GetNwk()->GetNetworkAddress() != Mac16Address("FF:FF"))
    {
        uint32_t pad = (g_zb.payloadBytes > 14) ? (g_zb.payloadBytes - 14) : 0;
        Ptr<Packet> p = Create<Packet>(pad);
        BenchSeqTsHeader hdr;
        hdr.SetNodeId(static_cast<uint16_t>(idx + 1));
        hdr.SetSeq(seq);
        hdr.SetTxTimeNs(Simulator::Now().GetNanoSeconds());
        p->AddHeader(hdr);

        NldeDataRequestParams req;
        req.m_dstAddrMode = UCST_BCST;
        req.m_dstAddr = g_zb.coord->GetNwk()->GetNetworkAddress();
        req.m_nsduHandle = static_cast<uint8_t>(seq & 0xFF);
        req.m_discoverRoute = ENABLE_ROUTE_DISCOVERY;
        s->GetNwk()->NldeDataRequest(req, p);
        g_metrics.txPackets++;
    }
    double nextDt = g_zb.expRng ? std::max(0.002, g_zb.expRng->GetValue()) : g_zb.intervalSec;
    Simulator::Schedule(Seconds(nextDt), &SendZigbeePeriodic, idx, seq + 1);
}

static void
ZigbeeJoinNext()
{
    if (g_zb.joinIdx >= g_zb.sensors.size())
    {
        if (!g_zb.trafficStarted)
        {
            g_zb.trafficStarted = true;
            double nowSec = Simulator::Now().GetSeconds();
            uint32_t n = static_cast<uint32_t>(g_zb.sensors.size());
            // Staggered route-discovery warmup probes
            for (uint32_t i = 0; i < n; ++i)
            {
                Simulator::ScheduleWithContext(g_zb.sensors[i]->GetNode()->GetId(),
                                               Seconds(0.10 + 0.12 * i),
                                               &SendZigbeeProbe,
                                               i);
            }
            double measureStartOffset = 0.12 * n + 1.0;
            g_metrics.firstTrafficSec = nowSec + measureStartOffset;
            if (g_zb.wf)
            {
                Simulator::Schedule(Seconds(measureStartOffset - 0.1),
                                    &WaveformGenerator::Start,
                                    g_zb.wf);
            }
            for (uint32_t i = 0; i < n; ++i)
            {
                double stagger = g_zb.expRng ? std::max(0.002, g_zb.expRng->GetValue()) : 0.01;
                Simulator::ScheduleWithContext(g_zb.sensors[i]->GetNode()->GetId(),
                                               Seconds(measureStartOffset + stagger),
                                               &SendZigbeePeriodic,
                                               i,
                                               1);
            }
        }
        return;
    }

    CapabilityInformation capa;
    capa.SetDeviceType(zigbee::MacDeviceType::ROUTER);
    capa.SetAllocateAddrOn(true);
    NlmeJoinRequestParams jp;
    jp.m_rejoinNetwork = zigbee::JoiningMethod::DIRECT_OR_REJOIN;
    jp.m_scanChannelList.channelPageCount = 1;
    jp.m_scanChannelList.channelsField[0] = ALL_CHANNELS;
    jp.m_capabilityInfo = capa.GetCapability();
    jp.m_extendedPanId = Mac64Address("00:00:00:00:00:00:CA:FE").ConvertToInt();

    Simulator::ScheduleWithContext(g_zb.sensors[g_zb.joinIdx]->GetNode()->GetId(),
                                   Seconds(0.01),
                                   &ZigbeeNwk::NlmeJoinRequest,
                                   g_zb.sensors[g_zb.joinIdx]->GetNwk(),
                                   jp);
}

static void
ZigbeeJoinConfirm(Ptr<ZigbeeStack> stack, NlmeJoinConfirmParams params)
{
    if (params.m_status == NwkStatus::SUCCESS)
    {
        NlmeStartRouterRequestParams sr;
        Simulator::ScheduleWithContext(stack->GetNode()->GetId(),
                                       Seconds(0.03),
                                       &ZigbeeNwk::NlmeStartRouterRequest,
                                       stack->GetNwk(),
                                       sr);
    }
    g_zb.joinIdx++;
    Simulator::Schedule(Seconds(0.06), &ZigbeeJoinNext);
}

static void
ZigbeeNwkFormConfirm(Ptr<ZigbeeStack> stack, NlmeNetworkFormationConfirmParams params)
{
    CapabilityInformation capa;
    capa.SetDeviceType(zigbee::MacDeviceType::ROUTER);
    capa.SetAllocateAddrOn(true);
    for (uint32_t i = 0; i < g_zb.sensors.size(); ++i)
    {
        NlmeDirectJoinRequestParams dp;
        dp.m_capabilityInfo = capa.GetCapability();
        dp.m_deviceAddr = Mac64Address(MakeExtAddr(i + 1).c_str());
        g_zb.coord->GetNwk()->NlmeDirectJoinRequest(dp);
    }
    ZigbeeJoinNext();
}

// ---------- 6LoWPAN IPv6/UDP helpers ----------
static void
OnSixLowPanRx(Ptr<Socket> socket)
{
    Address from;
    Ptr<Packet> p;
    while ((p = socket->RecvFrom(from)))
    {
        if (p->GetSize() >= 14)
        {
            BenchSeqTsHeader hdr;
            Ptr<Packet> copy = p->Copy();
            copy->RemoveHeader(hdr);
            RecordReceivedPacket(hdr.GetNodeId(), hdr.GetSeq(), p->GetSize(), hdr.GetTxTimeNs());
        }
    }
}

static void
SendSixLowPanPeriodic(Ptr<Socket> sock,
                      uint16_t nodeId,
                      Ipv6Address dstAddr,
                      uint16_t port,
                      uint32_t payloadBytes,
                      Ptr<ExponentialRandomVariable> expRng,
                      double stopSec,
                      uint32_t seq)
{
    if (Simulator::Now().GetSeconds() >= stopSec)
    {
        return;
    }
    uint32_t pad = (payloadBytes > 14) ? (payloadBytes - 14) : 0;
    Ptr<Packet> p = Create<Packet>(pad);
    BenchSeqTsHeader hdr;
    hdr.SetNodeId(nodeId);
    hdr.SetSeq(seq);
    hdr.SetTxTimeNs(Simulator::Now().GetNanoSeconds());
    p->AddHeader(hdr);

    sock->SendTo(p, 0, Inet6SocketAddress(dstAddr, port));
    g_metrics.txPackets++;

    double nextDt = std::max(0.002, expRng->GetValue());
    Simulator::Schedule(Seconds(nextDt),
                        &SendSixLowPanPeriodic,
                        sock,
                        nodeId,
                        dstAddr,
                        port,
                        payloadBytes,
                        expRng,
                        stopSec,
                        seq + 1);
}

// ---------- WirelessHART (IEC 62591 / IEEE 802.15.4e TSCH 10ms TDMA + 16-ch FHSS) ----------
struct HartQueuedPacket
{
    uint16_t nodeId;
    uint32_t seq;
    uint64_t enqueueTimeNs;
    uint32_t payloadBytes;
    uint8_t retriesLeft;
};

struct WirelessHartController
{
    Ptr<LrWpanNetDevice> coordDev;
    std::vector<Ptr<LrWpanNetDevice>> sensorDevs;
    std::vector<std::vector<HartQueuedPacket>> queues;
    std::vector<HartQueuedPacket> inFlight;
    std::vector<bool> hasInFlight;
    double slotSec{0.010}; // IEC 62591 standard 10 ms timeslot
    uint32_t superframeSlots{15};
    double stopSec{25.0};
    uint64_t asn{0};
    uint32_t nextSeq{1};
};

static WirelessHartController g_hart;

static void
SetLrWpanChannel(Ptr<LrWpanNetDevice> dev, uint8_t ch)
{
    Ptr<PhyPibAttributes> pib = Create<PhyPibAttributes>();
    pib->phyCurrentChannel = ch;
    dev->GetPhy()->PlmeSetAttributeRequest(phyCurrentChannel, pib);
    dev->GetPhy()->PlmeSetTRXStateRequest(IEEE_802_15_4_PHY_RX_ON);
}

static void
OnHartCoordDataIndication(McpsDataIndicationParams params, Ptr<Packet> p)
{
    if (p->GetSize() >= 14)
    {
        BenchSeqTsHeader hdr;
        Ptr<Packet> copy = p->Copy();
        copy->RemoveHeader(hdr);
        RecordReceivedPacket(hdr.GetNodeId(), hdr.GetSeq(), p->GetSize(), hdr.GetTxTimeNs());
    }
}

static void
OnHartDataConfirm(uint32_t sensorIdx, McpsDataConfirmParams params)
{
    if (sensorIdx >= g_hart.hasInFlight.size() || !g_hart.hasInFlight[sensorIdx])
    {
        return;
    }
    HartQueuedPacket pkt = g_hart.inFlight[sensorIdx];
    g_hart.hasInFlight[sensorIdx] = false;
    if (params.m_status != MacStatus::SUCCESS && pkt.retriesLeft > 0)
    {
        pkt.retriesLeft--;
        // Requeue at head so next hopped TSCH slot retries on a clean channel
        g_hart.queues[sensorIdx].insert(g_hart.queues[sensorIdx].begin(), pkt);
    }
}

static void
EnqueueHartSensorPacket(uint32_t sensorIdx,
                        uint32_t payloadBytes,
                        double intervalSec,
                        double stopSec)
{
    if (Simulator::Now().GetSeconds() >= stopSec)
    {
        return;
    }
    HartQueuedPacket qp;
    qp.nodeId = static_cast<uint16_t>(sensorIdx + 1);
    qp.seq = g_hart.nextSeq++;
    qp.enqueueTimeNs = Simulator::Now().GetNanoSeconds();
    qp.payloadBytes = payloadBytes;
    qp.retriesLeft = 1; // IEC 62591 allows retransmission on a different channel in next slot
    g_hart.queues[sensorIdx].push_back(qp);
    g_metrics.txPackets++;

    Simulator::Schedule(Seconds(intervalSec),
                        &EnqueueHartSensorPacket,
                        sensorIdx,
                        payloadBytes,
                        intervalSec,
                        stopSec);
}

static void
RunHartTimeslot()
{
    if (Simulator::Now().GetSeconds() >= g_hart.stopSec)
    {
        return;
    }
    uint32_t nSensors = static_cast<uint32_t>(g_hart.sensorDevs.size());
    if (nSensors > 0)
    {
        uint32_t sfSlots = std::max(nSensors, g_hart.superframeSlots);
        uint32_t slotIdx = static_cast<uint32_t>(g_hart.asn % sfSlots);
        int32_t activeSensor = -1;

        if (slotIdx < nSensors)
        {
            if (!g_hart.queues[slotIdx].empty() && !g_hart.hasInFlight[slotIdx])
            {
                activeSensor = static_cast<int32_t>(slotIdx);
            }
        }
        else
        {
            // IEC 62591 shared retransmission / overflow timeslot
            for (uint32_t k = 0; k < nSensors; ++k)
            {
                uint32_t cand = static_cast<uint32_t>((g_hart.asn + k) % nSensors);
                if (!g_hart.queues[cand].empty() && !g_hart.hasInFlight[cand])
                {
                    activeSensor = static_cast<int32_t>(cand);
                    break;
                }
            }
        }

        if (activeSensor >= 0)
        {
            uint32_t ownerIdx = static_cast<uint32_t>(activeSensor);
            // TSCH 16-channel hopping across IEEE 802.15.4 channels 11..26
            uint8_t ch = static_cast<uint8_t>(11 + ((g_hart.asn * 5 + ownerIdx) % 16));

            SetLrWpanChannel(g_hart.coordDev, ch);
            SetLrWpanChannel(g_hart.sensorDevs[ownerIdx], ch);

            HartQueuedPacket qp = g_hart.queues[ownerIdx].front();
            g_hart.queues[ownerIdx].erase(g_hart.queues[ownerIdx].begin());
            g_hart.inFlight[ownerIdx] = qp;
            g_hart.hasInFlight[ownerIdx] = true;

            uint32_t pad = (qp.payloadBytes > 14) ? (qp.payloadBytes - 14) : 0;
            Ptr<Packet> p = Create<Packet>(pad);
            BenchSeqTsHeader hdr;
            hdr.SetNodeId(qp.nodeId);
            hdr.SetSeq(qp.seq);
            hdr.SetTxTimeNs(qp.enqueueTimeNs);
            p->AddHeader(hdr);

            McpsDataRequestParams params;
            params.m_srcAddrMode = SHORT_ADDR;
            params.m_dstAddrMode = SHORT_ADDR;
            params.m_dstPanId = 0xCAFE;
            params.m_dstAddr = Mac16Address("00:01");
            params.m_msduHandle = static_cast<uint8_t>(qp.seq & 0xFF);
            params.m_txOptions = TX_OPTION_ACK;

            g_hart.sensorDevs[ownerIdx]->GetMac()->McpsDataRequest(params, p);
        }
    }
    g_hart.asn++;
    Simulator::Schedule(Seconds(g_hart.slotSec), &RunHartTimeslot);
}

static Ptr<SpectrumValue>
CreateWifi24GhzInterferencePsd(double rxInterferenceDbmAtCoord, double intfDistM)
{
    LrWpanSpectrumValueHelper svh;
    double pathLossDb = 40.2 + 28.0 * std::log10(std::max(1.0, intfDistM));
    double txPowerPerChDbm = rxInterferenceDbmAtCoord + pathLossDb;
    Ptr<SpectrumValue> psd = svh.CreateTxPowerSpectralDensity(txPowerPerChDbm, 11);
    *psd += *svh.CreateTxPowerSpectralDensity(txPowerPerChDbm, 12);
    *psd += *svh.CreateTxPowerSpectralDensity(txPowerPerChDbm, 13);
    *psd += *svh.CreateTxPowerSpectralDensity(txPowerPerChDbm, 14);
    return psd;
}

static void
RunIiot(const std::string& tech,
        uint32_t nNodes,
        double distance,
        double pktRate,
        uint32_t payloadBytes,
        double interferenceDbm,
        double simTime,
        uint32_t seed,
        const std::string& jsonOut,
        const std::string& animOut)
{
    RngSeedManager::SetSeed(54321);
    RngSeedManager::SetRun(seed);
    g_metrics = IiotMetrics{};
    g_zb = ZigbeeController{};
    g_hart = WirelessHartController{};

    NodeContainer coordNode;
    coordNode.Create(1);
    NodeContainer sensorNodes;
    sensorNodes.Create(nNodes);
    NodeContainer allNodes;
    allNodes.Add(coordNode);
    allNodes.Add(sensorNodes);

    // Shared 2.4 GHz SingleModelSpectrumChannel + LogDistancePropagationLossModel
    Ptr<SingleModelSpectrumChannel> channel = CreateObject<SingleModelSpectrumChannel>();
    Ptr<LogDistancePropagationLossModel> lossModel = CreateObject<LogDistancePropagationLossModel>();
    lossModel->SetAttribute("ReferenceDistance", DoubleValue(1.0));
    lossModel->SetAttribute("ReferenceLoss", DoubleValue(40.2));
    lossModel->SetAttribute("Exponent", DoubleValue(2.8));
    channel->AddPropagationLossModel(lossModel);
    channel->SetPropagationDelayModel(CreateObject<ConstantSpeedPropagationDelayModel>());

    LrWpanHelper lrWpanHelper;
    lrWpanHelper.SetChannel(channel);
    NetDeviceContainer lrwpanDevs = lrWpanHelper.Install(allNodes);

    Ptr<ConstantPositionMobilityModel> coordMob = CreateObject<ConstantPositionMobilityModel>();
    coordMob->SetPosition(Vector(0.0, 0.0, 1.5));
    coordNode.Get(0)->AggregateObject(coordMob);
    lrwpanDevs.Get(0)->GetObject<LrWpanNetDevice>()->GetPhy()->SetMobility(coordMob);

    Ptr<UniformRandomVariable> rVar = CreateObject<UniformRandomVariable>();
    rVar->SetAttribute("Min", DoubleValue(0.35 * distance));
    rVar->SetAttribute("Max", DoubleValue(distance));

    for (uint32_t i = 0; i < nNodes; ++i)
    {
        double angle = (2.0 * M_PI * i) / std::max<uint32_t>(1, nNodes);
        double rad = rVar->GetValue();
        Ptr<ConstantPositionMobilityModel> mob = CreateObject<ConstantPositionMobilityModel>();
        mob->SetPosition(Vector(rad * std::cos(angle), rad * std::sin(angle), 1.0));
        sensorNodes.Get(i)->AggregateObject(mob);
        lrwpanDevs.Get(i + 1)->GetObject<LrWpanNetDevice>()->GetPhy()->SetMobility(mob);
    }

    for (uint32_t i = 0; i < lrwpanDevs.GetN(); ++i)
    {
        Ptr<LrWpanNetDevice> dev = lrwpanDevs.Get(i)->GetObject<LrWpanNetDevice>();
        dev->GetPhy()->TraceConnectWithoutContext("PhyTxBegin", MakeCallback(&OnPhyTxBegin));
        dev->GetPhy()->TraceConnectWithoutContext("PhyRxEnd", MakeCallback(&OnPhyRxEnd));
    }

    Ptr<WaveformGenerator> wfPtr;
    NodeContainer intfNodes;
    if (interferenceDbm > -200.0)
    {
        intfNodes.Create(1);
        Ptr<ConstantPositionMobilityModel> intfMob = CreateObject<ConstantPositionMobilityModel>();
        double intfDist = distance * 0.4;
        intfMob->SetPosition(Vector(intfDist, 0.0, 1.5));
        intfNodes.Get(0)->AggregateObject(intfMob);

        WaveformGeneratorHelper wfHelper;
        wfHelper.SetChannel(channel);
        wfHelper.SetTxPowerSpectralDensity(CreateWifi24GhzInterferencePsd(interferenceDbm, intfDist));
        wfHelper.SetPhyAttribute("Period", TimeValue(MilliSeconds(4)));
        wfHelper.SetPhyAttribute("DutyCycle", DoubleValue(0.75));
        NetDeviceContainer wfDevs = wfHelper.Install(intfNodes);

        wfPtr = wfDevs.Get(0)
                    ->GetObject<NonCommunicatingNetDevice>()
                    ->GetPhy()
                    ->GetObject<WaveformGenerator>();
        wfPtr->SetMobility(intfMob);
    }

    double trafficStart = 2.0;
    double trafficStop = simTime - 0.8;
    double intervalSec = 1.0 / std::max(0.1, pktRate);
    g_metrics.firstTrafficSec = trafficStart;
    g_metrics.lastTrafficSec = trafficStop;

    ZigbeeHelper zigbee;
    ZigbeeStackContainer zbStacks;
    SixLowPanHelper sixlowpan;

    if (tech == "zigbee")
    {
        lrwpanDevs.Get(0)->GetObject<LrWpanNetDevice>()->GetMac()->SetExtendedAddress(
            "00:00:00:00:00:00:CA:FE");
        for (uint32_t i = 0; i < nNodes; ++i)
        {
            lrwpanDevs.Get(i + 1)->GetObject<LrWpanNetDevice>()->GetMac()->SetExtendedAddress(
                MakeExtAddr(i + 1).c_str());
        }

        zbStacks = zigbee.Install(lrwpanDevs);
        g_zb.coord = zbStacks.Get(0)->GetObject<ZigbeeStack>();
        g_zb.coord->GetNwk()->AssignStreams(10);
        g_zb.coord->GetNwk()->SetNlmeNetworkFormationConfirmCallback(
            MakeBoundCallback(&ZigbeeNwkFormConfirm, g_zb.coord));
        g_zb.coord->GetNwk()->SetNldeDataIndicationCallback(
            MakeBoundCallback(&ZigbeeDataIndication, g_zb.coord));
        g_zb.payloadBytes = payloadBytes;
        g_zb.intervalSec = intervalSec;
        g_zb.stopSec = trafficStop;
        g_zb.wf = wfPtr;
        g_zb.expRng = CreateObject<ExponentialRandomVariable>();
        g_zb.expRng->SetAttribute("Mean", DoubleValue(intervalSec));
        g_zb.expRng->SetAttribute("Bound", DoubleValue(intervalSec * 4.0));

        for (uint32_t i = 0; i < nNodes; ++i)
        {
            Ptr<ZigbeeStack> s = zbStacks.Get(i + 1)->GetObject<ZigbeeStack>();
            s->GetNwk()->AssignStreams(20 + i * 5);
            s->GetNwk()->SetNlmeJoinConfirmCallback(MakeBoundCallback(&ZigbeeJoinConfirm, s));
            s->GetNwk()->SetNldeDataIndicationCallback(MakeBoundCallback(&ZigbeeDataIndication, s));
            g_zb.sensors.push_back(s);
        }

        NlmeNetworkFormationRequestParams formParams;
        formParams.m_scanChannelList.channelPageCount = 1;
        formParams.m_scanChannelList.channelsField[0] = ALL_CHANNELS;
        formParams.m_scanDuration = 0;
        formParams.m_superFrameOrder = 15;
        formParams.m_beaconOrder = 15;
        Simulator::ScheduleWithContext(0,
                                       Seconds(0.01),
                                       &ZigbeeNwk::NlmeNetworkFormationRequest,
                                       g_zb.coord->GetNwk(),
                                       formParams);
    }
    else if (tech == "sixlowpan")
    {
        lrWpanHelper.CreateAssociatedPan(lrwpanDevs, 0xCAFE);

        InternetStackHelper internetv6;
        internetv6.Install(allNodes);

        NetDeviceContainer sixDevs = sixlowpan.Install(lrwpanDevs);

        Ipv6AddressHelper ipv6;
        ipv6.SetBase(Ipv6Address("2001:2::"), Ipv6Prefix(64));
        Ipv6InterfaceContainer ifaces = ipv6.Assign(sixDevs);

        uint16_t port = 5000;
        Ptr<Socket> rxSock = Socket::CreateSocket(coordNode.Get(0), UdpSocketFactory::GetTypeId());
        rxSock->Bind(Inet6SocketAddress(Ipv6Address::GetAny(), port));
        rxSock->SetRecvCallback(MakeCallback(&OnSixLowPanRx));

        if (wfPtr)
        {
            Simulator::Schedule(Seconds(trafficStart - 0.1), &WaveformGenerator::Start, wfPtr);
        }

        Ptr<ExponentialRandomVariable> sixExpRng = CreateObject<ExponentialRandomVariable>();
        sixExpRng->SetAttribute("Mean", DoubleValue(intervalSec));
        sixExpRng->SetAttribute("Bound", DoubleValue(intervalSec * 4.0));

        Ipv6Address coordIp = ifaces.GetAddress(0, 1);
        for (uint32_t i = 0; i < nNodes; ++i)
        {
            Ptr<Socket> txSock =
                Socket::CreateSocket(sensorNodes.Get(i), UdpSocketFactory::GetTypeId());
            double stagger = std::max(0.002, sixExpRng->GetValue());
            Simulator::Schedule(Seconds(trafficStart + stagger),
                                &SendSixLowPanPeriodic,
                                txSock,
                                static_cast<uint16_t>(i + 1),
                                coordIp,
                                port,
                                payloadBytes,
                                sixExpRng,
                                trafficStop,
                                1);
        }
    }
    else if (tech == "wirelesshart")
    {
        lrWpanHelper.CreateAssociatedPan(lrwpanDevs, 0xCAFE);

        g_hart.coordDev = lrwpanDevs.Get(0)->GetObject<LrWpanNetDevice>();
        g_hart.coordDev->GetMac()->SetMcpsDataIndicationCallback(
            MakeCallback(&OnHartCoordDataIndication));

        g_hart.queues.resize(nNodes);
        g_hart.inFlight.resize(nNodes);
        g_hart.hasInFlight.assign(nNodes, false);
        g_hart.stopSec = simTime - 0.1;

        if (wfPtr)
        {
            Simulator::Schedule(Seconds(trafficStart - 0.1), &WaveformGenerator::Start, wfPtr);
        }

        uint32_t targetSlots = static_cast<uint32_t>(std::round(intervalSec / g_hart.slotSec));
        g_hart.superframeSlots = std::max<uint32_t>(nNodes, targetSlots);
        double hartEnqueuePeriod =
            (targetSlots >= nNodes) ? (g_hart.superframeSlots * g_hart.slotSec) : intervalSec;

        for (uint32_t i = 0; i < nNodes; ++i)
        {
            Ptr<LrWpanNetDevice> sDev = lrwpanDevs.Get(i + 1)->GetObject<LrWpanNetDevice>();
            sDev->GetMac()->SetMacMaxFrameRetries(0);
            sDev->GetCsmaCa()->SetMacMinBE(0);
            sDev->GetCsmaCa()->SetMacMaxBE(1);
            sDev->GetCsmaCa()->SetMacMaxCSMABackoffs(0);
            sDev->GetMac()->SetMcpsDataConfirmCallback(MakeBoundCallback(&OnHartDataConfirm, i));
            g_hart.sensorDevs.push_back(sDev);

            // IEC 62591 superframe-synchronized sample arrival just before dedicated slot i
            double slotPhase = i * g_hart.slotSec;
            double firstSample = trafficStart + slotPhase;
            Simulator::Schedule(Seconds(firstSample),
                                &EnqueueHartSensorPacket,
                                i,
                                payloadBytes,
                                hartEnqueuePeriod,
                                trafficStop);
        }
        Simulator::Schedule(Seconds(trafficStart), &RunHartTimeslot);
    }
    else
    {
        NS_FATAL_ERROR("Unknown IIoT tech: " << tech);
    }

    AnimationInterface* anim = nullptr;
    if (!animOut.empty())
    {
        anim = new AnimationInterface(animOut);
        anim->SetMaxPktsPerTraceFile(4000);
        anim->UpdateNodeDescription(coordNode.Get(0), "Gateway/Coord");
        anim->UpdateNodeColor(coordNode.Get(0), 245, 158, 11);
        for (uint32_t i = 0; i < nNodes; ++i)
        {
            anim->UpdateNodeDescription(sensorNodes.Get(i), "Sensor-" + std::to_string(i + 1));
            anim->UpdateNodeColor(sensorNodes.Get(i), 16, 185, 129);
        }
    }

    Simulator::Stop(Seconds(simTime));
    Simulator::Run();

    double pdrPct = (g_metrics.txPackets > 0)
                        ? std::min(100.0, (100.0 * g_metrics.rxPackets) / g_metrics.txPackets)
                        : 0.0;
    double activeDur = std::max(1.0, g_metrics.lastTrafficSec - g_metrics.firstTrafficSec);
    double goodputKbps = (g_metrics.rxAppBytes * 8.0) / (activeDur * 1000.0);

    double meanDelayMs = 0.0;
    double p99DelayMs = 0.0;
    if (!g_metrics.delaysMs.empty())
    {
        double sum = 0.0;
        for (double d : g_metrics.delaysMs)
        {
            sum += d;
        }
        meanDelayMs = sum / g_metrics.delaysMs.size();
        std::vector<double> sorted = g_metrics.delaysMs;
        std::sort(sorted.begin(), sorted.end());
        size_t idx99 = std::min(sorted.size() - 1,
                                static_cast<size_t>(std::floor(0.99 * sorted.size())));
        p99DelayMs = sorted[idx99];
    }

    double meanJitterMs = 0.0;
    if (!g_metrics.jittersMs.empty())
    {
        double sumJ = 0.0;
        for (double j : g_metrics.jittersMs)
        {
            sumJ += j;
        }
        meanJitterMs = sumJ / g_metrics.jittersMs.size();
    }

    double totalActiveWindowAllNodes = (nNodes + 1) * activeDur;
    double sleepOrIdleTime =
        std::max(0.0, totalActiveWindowAllNodes - g_metrics.txAirTimeSec - g_metrics.rxAirTimeSec);
    double nonTxRxPowerW = (tech == "wirelesshart") ? 0.00018 : 0.00128;
    double totalEnergyJ = g_metrics.txAirTimeSec * 0.0522 + g_metrics.rxAirTimeSec * 0.0564 +
                          sleepOrIdleTime * nonTxRxPowerW;
    double rxBits = static_cast<double>(g_metrics.rxAppBytes) * 8.0;
    double energyPerBitUj = (rxBits > 0.0) ? ((totalEnergyJ * 1e6) / rxBits) : 0.0;
    double spectralEfficiencyBpsHz = (goodputKbps * 1000.0) / 2.0e6;

    std::ostringstream json;
    json << std::fixed << std::setprecision(4)
         << "{\n"
         << "  \"family\": \"iiot\",\n"
         << "  \"tech\": \"" << tech << "\",\n"
         << "  \"nNodes\": " << nNodes << ",\n"
         << "  \"distance\": " << distance << ",\n"
         << "  \"pktRate\": " << pktRate << ",\n"
         << "  \"payloadBytes\": " << payloadBytes << ",\n"
         << "  \"interferenceDbm\": " << interferenceDbm << ",\n"
         << "  \"seed\": " << seed << ",\n"
         << "  \"txPackets\": " << g_metrics.txPackets << ",\n"
         << "  \"rxPackets\": " << g_metrics.rxPackets << ",\n"
         << "  \"pdrPct\": " << pdrPct << ",\n"
         << "  \"goodputKbps\": " << goodputKbps << ",\n"
         << "  \"meanDelayMs\": " << meanDelayMs << ",\n"
         << "  \"p99DelayMs\": " << p99DelayMs << ",\n"
         << "  \"meanJitterMs\": " << meanJitterMs << ",\n"
         << "  \"spectralEfficiencyBpsHz\": " << spectralEfficiencyBpsHz << ",\n"
         << "  \"energyPerBitUj\": " << energyPerBitUj << "\n"
         << "}\n";

    std::cout << json.str();
    if (!jsonOut.empty())
    {
        std::ofstream out(jsonOut);
        out << json.str();
    }

    delete anim;
    g_zb = ZigbeeController{};
    g_hart = WirelessHartController{};
}

int
main(int argc, char* argv[])
{
    std::string tech = "wirelesshart";
    uint32_t nNodes = 15;
    double distance = 25.0;
    double pktRate = 2.0;
    uint32_t payloadBytes = 40;
    double interferenceDbm = -999.0;
    double simTime = 24.0;
    uint32_t seed = 1;
    std::string jsonOut = "";
    std::string animOut = "";

    CommandLine cmd(__FILE__);
    cmd.AddValue("tech", "zigbee | sixlowpan | wirelesshart", tech);
    cmd.AddValue("nNodes", "Number of sensor nodes (plus 1 coordinator)", nNodes);
    cmd.AddValue("distance", "Radius in meters", distance);
    cmd.AddValue("pktRate", "Packets per second per sensor", pktRate);
    cmd.AddValue("payloadBytes", "Application payload size in bytes", payloadBytes);
    cmd.AddValue("interferenceDbm", "2.4 GHz Wi-Fi Ch1 interference power in dBm (<-200 = off)", interferenceDbm);
    cmd.AddValue("simTime", "Total simulation time in seconds", simTime);
    cmd.AddValue("seed", "RNG Run number", seed);
    cmd.AddValue("jsonOut", "Path to write JSON summary", jsonOut);
    cmd.AddValue("animOut", "Optional path to write NetAnim XML", animOut);
    cmd.Parse(argc, argv);

    RunIiot(tech,
            nNodes,
            distance,
            pktRate,
            payloadBytes,
            interferenceDbm,
            simTime,
            seed,
            jsonOut,
            animOut);

    Simulator::Destroy();
    return 0;
}
