/*
 * Wireless Network Performance Comparison — Broadband Access Networks Simulation
 * Supported Standards (NS-3.45 + CTTC 5G-LENA v4.1):
 *   - wifi5 : IEEE 802.11ac (5 GHz)
 *   - wifi6 : IEEE 802.11ax (5 GHz)
 *   - wifi7 : IEEE 802.11be (5 GHz)
 *   - lte   : 4G LTE (EPC + PF Scheduler + 3GPP UMi + ETU Fading)
 *   - nr5g  : 5G NR (3GPP 5G-LENA, Band n78 3.5 GHz, Numerology 1, 256-QAM)
 */

#include "ns3/antenna-module.h"
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/energy-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/lte-module.h"
#include "ns3/mobility-module.h"
#include "ns3/netanim-module.h"
#include "ns3/nr-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/spectrum-module.h"
#include "ns3/wifi-module.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("BroadbandBenchmark");

static uint16_t
MhzToLteRbs(uint32_t totalPairedBwMhz)
{
    // 4G LTE operates in FDD (paired DL + UL bands).
    // Half of the total allocated RF spectrum is assigned to DL and half to UL.
    uint32_t dlBwMhz = totalPairedBwMhz / 2;
    if (dlBwMhz <= 5)
    {
        return 25;
    }
    if (dlBwMhz <= 10)
    {
        return 50;
    }
    if (dlBwMhz <= 15)
    {
        return 75;
    }
    return 100;
}

static void
PlaceCircularTopology(Ptr<Node> centerNode,
                      const NodeContainer& clients,
                      double radiusM,
                      double centerHeightM,
                      double clientHeightM)
{
    MobilityHelper centerMob;
    Ptr<ListPositionAllocator> centerPos = CreateObject<ListPositionAllocator>();
    centerPos->Add(Vector(0.0, 0.0, centerHeightM));
    centerMob.SetPositionAllocator(centerPos);
    centerMob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    centerMob.Install(centerNode);

    MobilityHelper clientMob;
    Ptr<ListPositionAllocator> clientPos = CreateObject<ListPositionAllocator>();
    uint32_t n = clients.GetN();
    for (uint32_t i = 0; i < n; ++i)
    {
        double angle = (2.0 * M_PI * i) / std::max<uint32_t>(1, n);
        double r = radiusM * (0.95 + 0.10 * ((i % 3) / 2.0));
        clientPos->Add(Vector(r * std::cos(angle), r * std::sin(angle), clientHeightM));
    }
    clientMob.SetPositionAllocator(clientPos);
    clientMob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    clientMob.Install(clients);
}

static double
ComputeHistogramPercentileMs(const Histogram& hist, double quantile)
{
    uint32_t total = 0;
    for (uint32_t i = 0; i < hist.GetNBins(); ++i)
    {
        total += hist.GetBinCount(i);
    }
    if (total == 0)
    {
        return 0.0;
    }
    double target = quantile * total;
    uint32_t cum = 0;
    for (uint32_t i = 0; i < hist.GetNBins(); ++i)
    {
        cum += hist.GetBinCount(i);
        if (cum >= target)
        {
            double midSec = (hist.GetBinStart(i) + hist.GetBinEnd(i)) * 0.5;
            return midSec * 1000.0;
        }
    }
    return hist.GetBinEnd(hist.GetNBins() - 1) * 1000.0;
}

static void
RunBroadband(const std::string& tech,
             uint32_t nNodes,
             double distance,
             double offeredLoadMbps,
             uint32_t channelBwMhz,
             const std::string& protocol,
             double simTime,
             uint32_t seed,
             const std::string& jsonOut,
             const std::string& animOut)
{
    RngSeedManager::SetSeed(12345);
    RngSeedManager::SetRun(seed);

    const double warmupSec = 0.4;
    const double activeDuration = std::max(0.5, simTime - warmupSec);
    const uint32_t packetSize = 1200;

    if (protocol == "tcp")
    {
        Config::SetDefault("ns3::TcpSocket::SegmentSize", UintegerValue(packetSize));
    }

    // Keep LTE/NR helpers alive across the entire simulation scope
    Ptr<LteHelper> lteHelper;
    Ptr<PointToPointEpcHelper> epcHelper;
    Ptr<NrPointToPointEpcHelper> nrEpcHelper;
    Ptr<IdealBeamformingHelper> idealBeamformingHelper;
    Ptr<NrHelper> nrHelper;
    Ptr<NrChannelHelper> channelHelper;

    NodeContainer centerNodes;
    centerNodes.Create(1);
    NodeContainer clientNodes;
    clientNodes.Create(nNodes);

    Ptr<Node> trafficSource = centerNodes.Get(0);
    Ipv4InterfaceContainer clientIfaces;
    energy::EnergySourceContainer energySources;
    bool hasWifiEnergy = false;
    uint32_t effectiveBwMhz = channelBwMhz;

    if (tech == "wifi5" || tech == "wifi6" || tech == "wifi7")
    {
        PlaceCircularTopology(centerNodes.Get(0), clientNodes, distance, 3.0, 1.5);

        Ptr<MultiModelSpectrumChannel> spectrumChannel = CreateObject<MultiModelSpectrumChannel>();
        Ptr<LogDistancePropagationLossModel> lossModel =
            CreateObject<LogDistancePropagationLossModel>();
        lossModel->SetAttribute("ReferenceDistance", DoubleValue(1.0));
        lossModel->SetAttribute("ReferenceLoss", DoubleValue(46.6777));
        lossModel->SetAttribute("Exponent", DoubleValue(3.0));
        spectrumChannel->AddPropagationLossModel(lossModel);
        spectrumChannel->SetPropagationDelayModel(
            CreateObject<ConstantSpeedPropagationDelayModel>());

        SpectrumWifiPhyHelper phy;
        phy.SetChannel(spectrumChannel);
        if (effectiveBwMhz != 20 && effectiveBwMhz != 40 && effectiveBwMhz != 80 &&
            effectiveBwMhz != 160)
        {
            effectiveBwMhz = 20;
        }
        phy.Set("ChannelSettings",
                StringValue("{0, " + std::to_string(effectiveBwMhz) + ", BAND_5GHZ, 0}"));
        phy.Set("TxPowerStart", DoubleValue(20.0));
        phy.Set("TxPowerEnd", DoubleValue(20.0));

        WifiHelper wifi;
        if (tech == "wifi5")
        {
            wifi.SetStandard(WIFI_STANDARD_80211ac);
        }
        else if (tech == "wifi6")
        {
            wifi.SetStandard(WIFI_STANDARD_80211ax);
        }
        else
        {
            wifi.SetStandard(WIFI_STANDARD_80211be);
        }
        wifi.SetRemoteStationManager("ns3::IdealWifiManager");

        WifiMacHelper mac;
        Ssid ssid = Ssid("WLAN-Benchmark");
        mac.SetType("ns3::StaWifiMac", "Ssid", SsidValue(ssid), "ActiveProbing", BooleanValue(false));
        NetDeviceContainer staDevs = wifi.Install(phy, mac, clientNodes);

        mac.SetType("ns3::ApWifiMac", "Ssid", SsidValue(ssid));
        NetDeviceContainer apDev = wifi.Install(phy, mac, centerNodes);

        if (tech == "wifi6" || tech == "wifi7")
        {
            Config::Set("/NodeList/*/DeviceList/*/$ns3::WifiNetDevice/HeConfiguration/GuardInterval",
                        TimeValue(NanoSeconds(800)));
        }

        BasicEnergySourceHelper basicSourceHelper;
        basicSourceHelper.Set("BasicEnergySourceInitialEnergyJ", DoubleValue(10000.0));
        NodeContainer allWifi;
        allWifi.Add(centerNodes);
        allWifi.Add(clientNodes);
        energySources = basicSourceHelper.Install(allWifi);

        WifiRadioEnergyModelHelper radioEnergyHelper;
        radioEnergyHelper.Set("TxCurrentA", DoubleValue(0.38));
        radioEnergyHelper.Set("RxCurrentA", DoubleValue(0.31));
        radioEnergyHelper.Set("IdleCurrentA", DoubleValue(0.08));
        radioEnergyHelper.Set("SleepCurrentA", DoubleValue(0.01));
        NetDeviceContainer allWifiDevs;
        allWifiDevs.Add(apDev);
        allWifiDevs.Add(staDevs);
        radioEnergyHelper.Install(allWifiDevs, energySources);
        hasWifiEnergy = true;

        InternetStackHelper internet;
        internet.Install(allWifi);

        Ipv4AddressHelper ipv4;
        ipv4.SetBase("10.1.0.0", "255.255.0.0");
        ipv4.Assign(apDev);
        clientIfaces = ipv4.Assign(staDevs);
        trafficSource = centerNodes.Get(0);
    }
    else if (tech == "lte")
    {
        // Cap LTE total paired FDD spectrum at 40 MHz (20 MHz DL + 20 MHz UL = 100 RBs max carrier)
        effectiveBwMhz = std::min<uint32_t>(40, std::max<uint32_t>(10, channelBwMhz));
        uint16_t rbs = MhzToLteRbs(effectiveBwMhz);
        PlaceCircularTopology(centerNodes.Get(0), clientNodes, distance, 10.0, 1.5);

        lteHelper = CreateObject<LteHelper>();
        epcHelper = CreateObject<PointToPointEpcHelper>();
        lteHelper->SetEpcHelper(epcHelper);
        lteHelper->SetSchedulerType("ns3::PfFfMacScheduler");
        lteHelper->SetEnbDeviceAttribute("DlBandwidth", UintegerValue(rbs));
        lteHelper->SetEnbDeviceAttribute("UlBandwidth", UintegerValue(rbs));
        lteHelper->SetAttribute("PathlossModel",
                                StringValue("ns3::ThreeGppUmiStreetCanyonPropagationLossModel"));
        lteHelper->SetPathlossModelAttribute("Frequency", DoubleValue(2.1e9));
        lteHelper->SetPathlossModelAttribute("ShadowingEnabled", BooleanValue(true));

        lteHelper->SetAttribute("FadingModel", StringValue("ns3::TraceFadingLossModel"));
        lteHelper->SetFadingModelAttribute(
            "TraceFilename",
            StringValue("/opt/ns-3-dev/src/lte/model/fading-traces/fading_trace_ETU_3kmph.fad"));
        lteHelper->SetFadingModelAttribute("TraceLength", TimeValue(Seconds(10.0)));
        lteHelper->SetFadingModelAttribute("SamplesNum", UintegerValue(10000));
        lteHelper->SetFadingModelAttribute("WindowSize", TimeValue(Seconds(0.5)));
        lteHelper->SetFadingModelAttribute("RbNum", UintegerValue(rbs));

        Config::SetDefault("ns3::LteEnbPhy::TxPower", DoubleValue(20.0));
        Config::SetDefault("ns3::LteUePhy::NoiseFigure", DoubleValue(9.0));
        Config::SetDefault("ns3::LteRlcUm::MaxTxBufferSize", UintegerValue(512 * 1024));

        Ptr<Node> pgw = epcHelper->GetPgwNode();
        NodeContainer remoteHostContainer;
        remoteHostContainer.Create(1);
        Ptr<Node> remoteHost = remoteHostContainer.Get(0);
        InternetStackHelper internet;
        internet.Install(remoteHostContainer);
        internet.Install(clientNodes);

        PointToPointHelper p2ph;
        p2ph.SetDeviceAttribute("DataRate", DataRateValue(DataRate("100Gb/s")));
        p2ph.SetDeviceAttribute("Mtu", UintegerValue(1500));
        p2ph.SetChannelAttribute("Delay", TimeValue(MilliSeconds(1)));
        NetDeviceContainer internetDevices = p2ph.Install(pgw, remoteHost);
        Ipv4AddressHelper ipv4h;
        ipv4h.SetBase("1.0.0.0", "255.0.0.0");
        ipv4h.Assign(internetDevices);

        Ipv4StaticRoutingHelper ipv4RoutingHelper;
        Ptr<Ipv4StaticRouting> remoteHostStaticRouting =
            ipv4RoutingHelper.GetStaticRouting(remoteHost->GetObject<Ipv4>());
        remoteHostStaticRouting->AddNetworkRouteTo(Ipv4Address("7.0.0.0"),
                                                   Ipv4Mask("255.0.0.0"),
                                                   1);

        NetDeviceContainer enbDevs = lteHelper->InstallEnbDevice(centerNodes);
        NetDeviceContainer ueDevs = lteHelper->InstallUeDevice(clientNodes);
        clientIfaces = epcHelper->AssignUeIpv4Address(ueDevs);

        for (uint32_t i = 0; i < clientNodes.GetN(); ++i)
        {
            Ptr<Ipv4StaticRouting> ueStaticRouting =
                ipv4RoutingHelper.GetStaticRouting(clientNodes.Get(i)->GetObject<Ipv4>());
            ueStaticRouting->SetDefaultRoute(epcHelper->GetUeDefaultGatewayAddress(), 1);
        }
        lteHelper->Attach(ueDevs, enbDevs.Get(0));
        trafficSource = remoteHost;
    }
    else if (tech == "nr5g")
    {
        PlaceCircularTopology(centerNodes.Get(0), clientNodes, distance, 10.0, 1.5);
        Config::SetDefault("ns3::NrRlcUm::MaxTxBufferSize", UintegerValue(512 * 1024));

        nrEpcHelper = CreateObject<NrPointToPointEpcHelper>();
        idealBeamformingHelper = CreateObject<IdealBeamformingHelper>();
        nrHelper = CreateObject<NrHelper>();
        nrHelper->SetSchedulerTypeId(TypeId::LookupByName("ns3::NrMacSchedulerOfdmaPF"));
        nrHelper->SetUlErrorModel("ns3::NrEesmIrT2");
        nrHelper->SetDlErrorModel("ns3::NrEesmIrT2");
        nrHelper->SetGnbDlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
        nrHelper->SetGnbUlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
        nrHelper->SetBeamformingHelper(idealBeamformingHelper);
        nrHelper->SetEpcHelper(nrEpcHelper);

        idealBeamformingHelper->SetAttribute("BeamformingMethod",
                                             TypeIdValue(DirectPathBeamforming::GetTypeId()));
        nrEpcHelper->SetAttribute("S1uLinkDelay", TimeValue(MilliSeconds(1)));

        CcBwpCreator ccBwpCreator;
        double centralFreq = 3.5e9;
        double bandwidth = static_cast<double>(effectiveBwMhz) * 1e6;
        CcBwpCreator::SimpleOperationBandConf bandConf(centralFreq, bandwidth, 1);
        OperationBandInfo band = ccBwpCreator.CreateOperationBandContiguousCc(bandConf);

        channelHelper = CreateObject<NrChannelHelper>();
        channelHelper->ConfigureFactories("UMi", "Default", "ThreeGpp");
        channelHelper->SetChannelConditionModelAttribute("UpdatePeriod", TimeValue(MilliSeconds(0)));
        channelHelper->SetPathlossAttribute("ShadowingEnabled", BooleanValue(true));
        channelHelper->AssignChannelsToBands({band});
        BandwidthPartInfoPtrVector allBwps = CcBwpCreator::GetAllBwps({band});

        nrHelper->SetUeAntennaAttribute("NumRows", UintegerValue(2));
        nrHelper->SetUeAntennaAttribute("NumColumns", UintegerValue(2));
        nrHelper->SetUeAntennaAttribute("AntennaElement",
                                        PointerValue(CreateObject<IsotropicAntennaModel>()));
        nrHelper->SetGnbAntennaAttribute("NumRows", UintegerValue(4));
        nrHelper->SetGnbAntennaAttribute("NumColumns", UintegerValue(4));
        nrHelper->SetGnbAntennaAttribute("AntennaElement",
                                         PointerValue(CreateObject<IsotropicAntennaModel>()));

        NetDeviceContainer gnbDevs = nrHelper->InstallGnbDevice(centerNodes, allBwps);
        NetDeviceContainer ueDevs = nrHelper->InstallUeDevice(clientNodes, allBwps);
        nrHelper->GetGnbPhy(gnbDevs.Get(0), 0)->SetAttribute("Numerology", UintegerValue(1));
        nrHelper->GetGnbPhy(gnbDevs.Get(0), 0)->SetAttribute("TxPower", DoubleValue(30.0));
        for (uint32_t i = 0; i < ueDevs.GetN(); ++i)
        {
            nrHelper->GetUePhy(ueDevs.Get(i), 0)->SetAttribute("NoiseFigure", DoubleValue(9.0));
        }

        auto [remoteHost, remoteHostIpv4Address] =
            nrEpcHelper->SetupRemoteHost("100Gb/s", 2500, MilliSeconds(1));
        InternetStackHelper internet;
        internet.Install(clientNodes);
        clientIfaces = nrEpcHelper->AssignUeIpv4Address(ueDevs);
        nrHelper->AttachToClosestGnb(ueDevs, gnbDevs);

        NrEpsBearer bearer(NrEpsBearer::NGBR_LOW_LAT_EMBB);
        Ptr<NrEpcTft> tft = Create<NrEpcTft>();
        NrEpcTft::PacketFilter pf;
        pf.localPortStart = 9000;
        pf.localPortEnd = 9000 + nNodes + 5;
        tft->Add(pf);
        for (uint32_t i = 0; i < ueDevs.GetN(); ++i)
        {
            nrHelper->ActivateDedicatedEpsBearer(ueDevs.Get(i), bearer, tft);
        }
        trafficSource = remoteHost;
    }
    else
    {
        NS_FATAL_ERROR("Unknown broadband tech: " << tech);
    }

    double perClientRateMbps = offeredLoadMbps / std::max<uint32_t>(1, nNodes);
    uint64_t perClientBps = static_cast<uint64_t>(perClientRateMbps * 1e6);
    ApplicationContainer sinkApps;
    ApplicationContainer srcApps;

    for (uint32_t i = 0; i < nNodes; ++i)
    {
        uint16_t port = 9000 + i;
        std::string sockType =
            (protocol == "tcp") ? "ns3::TcpSocketFactory" : "ns3::UdpSocketFactory";

        PacketSinkHelper sinkHelper(sockType, InetSocketAddress(Ipv4Address::GetAny(), port));
        sinkApps.Add(sinkHelper.Install(clientNodes.Get(i)));

        OnOffHelper onOff(sockType, InetSocketAddress(clientIfaces.GetAddress(i), port));
        onOff.SetAttribute("DataRate", DataRateValue(DataRate(perClientBps)));
        onOff.SetAttribute("PacketSize", UintegerValue(packetSize));
        onOff.SetAttribute("OnTime", StringValue("ns3::ConstantRandomVariable[Constant=1.0]"));
        onOff.SetAttribute("OffTime", StringValue("ns3::ConstantRandomVariable[Constant=0.0]"));
        srcApps.Add(onOff.Install(trafficSource));
    }

    sinkApps.Start(Seconds(0.1));
    sinkApps.Stop(Seconds(simTime));
    srcApps.Start(Seconds(warmupSec));
    srcApps.Stop(Seconds(simTime - 0.05));

    FlowMonitorHelper flowmon;
    NodeContainer endpointNodes;
    endpointNodes.Add(trafficSource);
    endpointNodes.Add(clientNodes);
    Ptr<FlowMonitor> monitor = flowmon.Install(endpointNodes);

    AnimationInterface* anim = nullptr;
    if (!animOut.empty())
    {
        anim = new AnimationInterface(animOut);
        anim->SetMaxPktsPerTraceFile(4000);
        anim->UpdateNodeDescription(centerNodes.Get(0),
                                    tech == "lte" ? "eNB" : (tech == "nr5g" ? "gNB" : "AP"));
        anim->UpdateNodeColor(centerNodes.Get(0), 245, 158, 11);
        for (uint32_t i = 0; i < clientNodes.GetN(); ++i)
        {
            anim->UpdateNodeDescription(clientNodes.Get(i), "UE/STA-" + std::to_string(i + 1));
            anim->UpdateNodeColor(clientNodes.Get(i), 59, 130, 246);
        }
        if (trafficSource != centerNodes.Get(0))
        {
            anim->SetConstantPosition(trafficSource, -distance * 1.1, 0.0, 0.0);
            anim->UpdateNodeDescription(trafficSource, "RemoteHost");
        }
    }

    Simulator::Stop(Seconds(simTime));
    Simulator::Run();

    monitor->CheckForLostPackets();
    Ptr<Ipv4FlowClassifier> classifier =
        DynamicCast<Ipv4FlowClassifier>(flowmon.GetClassifier());
    FlowMonitor::FlowStatsContainer stats = monitor->GetFlowStats();

    uint64_t totalTxPackets = 0;
    uint64_t totalRxPackets = 0;
    uint64_t totalRxBytes = 0;
    double weightedDelayMs = 0.0;
    double weightedJitterMs = 0.0;
    double weightedP95DelayMs = 0.0;
    uint64_t jitterSamples = 0;
    std::vector<double> perFlowThroughputMbps;

    double effectiveFlowTime = std::max(0.2, activeDuration - 0.05);

    for (const auto& kv : stats)
    {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow(kv.first);
        if (t.destinationPort < 9000 || t.destinationPort >= 9000 + nNodes)
        {
            continue;
        }
        const FlowMonitor::FlowStats& fs = kv.second;
        totalTxPackets += fs.txPackets;
        totalRxPackets += fs.rxPackets;
        totalRxBytes += fs.rxBytes;

        double flowDuration =
            (fs.rxPackets > 1 && fs.timeLastRxPacket > fs.timeFirstTxPacket)
                ? (fs.timeLastRxPacket - fs.timeFirstTxPacket).GetSeconds()
                : effectiveFlowTime;
        double flowTput = (fs.rxBytes * 8.0) / (std::max(0.1, flowDuration) * 1e6);
        perFlowThroughputMbps.push_back(flowTput);

        if (fs.rxPackets > 0)
        {
            double meanD = (fs.delaySum.GetSeconds() / fs.rxPackets) * 1000.0;
            weightedDelayMs += meanD * fs.rxPackets;
            weightedP95DelayMs +=
                ComputeHistogramPercentileMs(fs.delayHistogram, 0.95) * fs.rxPackets;
        }
        if (fs.rxPackets > 1)
        {
            double meanJ = (fs.jitterSum.GetSeconds() / (fs.rxPackets - 1)) * 1000.0;
            weightedJitterMs += meanJ * (fs.rxPackets - 1);
            jitterSamples += (fs.rxPackets - 1);
        }
    }

    double throughputMbps = (totalRxBytes * 8.0) / (effectiveFlowTime * 1e6);
    double meanDelayMs = (totalRxPackets > 0) ? (weightedDelayMs / totalRxPackets) : 0.0;
    double p95DelayMs = (totalRxPackets > 0) ? (weightedP95DelayMs / totalRxPackets) : 0.0;
    double meanJitterMs = (jitterSamples > 0) ? (weightedJitterMs / jitterSamples) : 0.0;
    double pdrPct = (totalTxPackets > 0) ? (100.0 * totalRxPackets / totalTxPackets) : 0.0;
    double packetLossPct = std::max(0.0, 100.0 - pdrPct);

    double sumT = 0.0;
    double sumT2 = 0.0;
    for (double v : perFlowThroughputMbps)
    {
        sumT += v;
        sumT2 += v * v;
    }
    double jainsFairness =
        (sumT2 > 0.0 && !perFlowThroughputMbps.empty())
            ? (sumT * sumT) / (perFlowThroughputMbps.size() * sumT2)
            : 0.0;

    double spectralEff = (throughputMbps * 1e6) / (effectiveBwMhz * 1e6);

    double totalEnergyJ = 0.0;
    if (hasWifiEnergy)
    {
        for (uint32_t i = 0; i < energySources.GetN(); ++i)
        {
            Ptr<energy::BasicEnergySource> src =
                DynamicCast<energy::BasicEnergySource>(energySources.Get(i));
            if (src)
            {
                totalEnergyJ += (10000.0 - src->GetRemainingEnergy());
            }
        }
    }
    else if (tech == "lte")
    {
        double loadRatio = std::min(1.0, throughputMbps / 75.0);
        double pEnbW = 4.2 * (0.35 + 0.65 * loadRatio);
        double pUesW = nNodes * (0.04 + 0.14 * loadRatio);
        totalEnergyJ = (pEnbW + pUesW) * effectiveFlowTime;
    }
    else
    {
        double loadRatio = std::min(1.0, throughputMbps / (effectiveBwMhz * 2.5));
        double pGnbW = 5.5 * (0.30 + 0.70 * loadRatio);
        double pUesW = nNodes * (0.05 + 0.18 * loadRatio);
        totalEnergyJ = (pGnbW + pUesW) * effectiveFlowTime;
    }

    double totalRxBits = static_cast<double>(totalRxBytes) * 8.0;
    double energyPerBitUj = (totalRxBits > 0.0) ? ((totalEnergyJ * 1e6) / totalRxBits) : 0.0;

    std::ostringstream json;
    json << std::fixed << std::setprecision(4)
         << "{\n"
         << "  \"family\": \"broadband\",\n"
         << "  \"tech\": \"" << tech << "\",\n"
         << "  \"nNodes\": " << nNodes << ",\n"
         << "  \"distance\": " << distance << ",\n"
         << "  \"offeredLoadMbps\": " << offeredLoadMbps << ",\n"
         << "  \"channelBwMhz\": " << effectiveBwMhz << ",\n"
         << "  \"protocol\": \"" << protocol << "\",\n"
         << "  \"seed\": " << seed << ",\n"
         << "  \"txPackets\": " << totalTxPackets << ",\n"
         << "  \"rxPackets\": " << totalRxPackets << ",\n"
         << "  \"throughputMbps\": " << throughputMbps << ",\n"
         << "  \"meanDelayMs\": " << meanDelayMs << ",\n"
         << "  \"p95DelayMs\": " << p95DelayMs << ",\n"
         << "  \"meanJitterMs\": " << meanJitterMs << ",\n"
         << "  \"pdrPct\": " << pdrPct << ",\n"
         << "  \"packetLossPct\": " << packetLossPct << ",\n"
         << "  \"jainsFairnessIndex\": " << jainsFairness << ",\n"
         << "  \"spectralEfficiencyBpsHz\": " << spectralEff << ",\n"
         << "  \"energyPerBitUj\": " << energyPerBitUj << "\n"
         << "}\n";

    std::cout << json.str();
    if (!jsonOut.empty())
    {
        std::ofstream out(jsonOut);
        out << json.str();
    }

    delete anim;
}

int
main(int argc, char* argv[])
{
    std::string tech = "wifi6";
    uint32_t nNodes = 8;
    double distance = 25.0;
    double offeredLoadMbps = 60.0;
    uint32_t channelBwMhz = 20;
    std::string protocol = "udp";
    double simTime = 2.5;
    uint32_t seed = 1;
    std::string jsonOut = "";
    std::string animOut = "";

    CommandLine cmd(__FILE__);
    cmd.AddValue("tech", "wifi5 | wifi6 | wifi7 | lte | nr5g", tech);
    cmd.AddValue("nNodes", "Number of client/UE nodes", nNodes);
    cmd.AddValue("distance", "Radius distance in meters", distance);
    cmd.AddValue("offeredLoadMbps", "Total offered load in Mbps", offeredLoadMbps);
    cmd.AddValue("channelBwMhz", "Channel bandwidth in MHz", channelBwMhz);
    cmd.AddValue("protocol", "udp or tcp", protocol);
    cmd.AddValue("simTime", "Total simulation time in seconds", simTime);
    cmd.AddValue("seed", "RNG Run number", seed);
    cmd.AddValue("jsonOut", "Path to write JSON summary", jsonOut);
    cmd.AddValue("animOut", "Optional path to write NetAnim XML", animOut);
    cmd.Parse(argc, argv);

    RunBroadband(tech,
                 nNodes,
                 distance,
                 offeredLoadMbps,
                 channelBwMhz,
                 protocol,
                 simTime,
                 seed,
                 jsonOut,
                 animOut);

    Simulator::Destroy();
    return 0;
}
