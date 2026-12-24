import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { DiscoveredBusinessItem } from '../../types/discovery';

interface BusinessMapProps {
  businesses: DiscoveredBusinessItem[];
  centerLat: number;
  centerLon: number;
  onSelectBusiness: (companyId: string) => void;
}

function hasValidCoordinates(item: DiscoveredBusinessItem): item is DiscoveredBusinessItem & {
  latitude: number;
  longitude: number;
} {
  if (item.latitude === null || item.longitude === null) return false;
  if (!Number.isFinite(item.latitude) || !Number.isFinite(item.longitude)) return false;
  if (Math.abs(item.latitude) > 90 || Math.abs(item.longitude) > 180) return false;
  // Guard against placeholder (0, 0) Null Island coordinates.
  if (item.latitude === 0 && item.longitude === 0) return false;
  return true;
}

function createMarkerIcon(item: DiscoveredBusinessItem): L.DivIcon {
  const bg = item.saved_to_crm
    ? '#38bdf8' // sky: saved to CRM
    : item.website_url
      ? '#34d399' // emerald: website available
      : '#fbbf24'; // amber: website not found in available sources

  return L.divIcon({
    className: 'kasazmi-osm-marker',
    html: `<span style="display:block;width:14px;height:14px;border-radius:9999px;background:${bg};border:2px solid #020617;box-shadow:0 0 0 2px rgba(255,255,255,0.22);"></span>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7],
    popupAnchor: [0, -8],
  });
}

function buildSafePopupElement(
  item: DiscoveredBusinessItem,
  onSelectBusiness: (companyId: string) => void,
): HTMLElement {
  const container = document.createElement('div');
  container.style.minWidth = '190px';
  container.style.fontFamily = 'Inter, system-ui, sans-serif';
  container.style.color = '#0f172a';

  const title = document.createElement('p');
  title.textContent = item.legal_name;
  title.style.fontWeight = '700';
  title.style.fontSize = '13px';
  title.style.margin = '0 0 4px 0';
  container.appendChild(title);

  const meta = document.createElement('p');
  meta.textContent = `${item.industry ?? 'Business'} · ${item.city}`;
  meta.style.fontSize = '11px';
  meta.style.color = '#475569';
  meta.style.margin = '0 0 4px 0';
  container.appendChild(meta);

  const site = document.createElement('p');
  site.textContent = item.website_url
    ? 'Website listed'
    : 'Website not found in available sources';
  site.style.fontSize = '11px';
  site.style.color = item.website_url ? '#047857' : '#b45309';
  site.style.margin = '0 0 8px 0';
  container.appendChild(site);

  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = 'Open Details';
  btn.style.background = '#0f172a';
  btn.style.color = '#ecfdf5';
  btn.style.border = 'none';
  btn.style.borderRadius = '6px';
  btn.style.padding = '5px 10px';
  btn.style.fontSize = '11px';
  btn.style.fontWeight = '600';
  btn.style.cursor = 'pointer';
  btn.addEventListener('click', () => onSelectBusiness(item.id));
  container.appendChild(btn);

  return container;
}

export function BusinessMap({
  businesses,
  centerLat,
  centerLon,
  onSelectBusiness,
}: BusinessMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const validItems = businesses.filter(hasValidCoordinates);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [centerLat, centerLon],
      zoom: 12,
      scrollWheelZoom: true,
    });

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors',
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, [centerLat, centerLon]);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerGroupRef.current;
    if (!map || !layer) return;

    layer.clearLayers();

    if (validItems.length === 0) {
      map.setView([centerLat, centerLon], 12);
      return;
    }

    const bounds = L.latLngBounds([]);
    for (const item of validItems) {
      const marker = L.marker([item.latitude, item.longitude], {
        icon: createMarkerIcon(item),
      });
      marker.bindPopup(buildSafePopupElement(item, onSelectBusiness));
      marker.addTo(layer);
      bounds.extend([item.latitude, item.longitude]);
    }

    if (validItems.length === 1) {
      map.setView([validItems[0].latitude, validItems[0].longitude], 14);
    } else if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 15 });
    }
  }, [businesses, centerLat, centerLon, onSelectBusiness, validItems]);

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/70">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-2.5 text-xs text-slate-300">
        <span>
          Showing <strong>{validItems.length}</strong> mapped business(es)
          {businesses.length - validItems.length > 0
            ? ` · ${businesses.length - validItems.length} skipped (no valid coordinates)`
            : ''}
        </span>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
            Website listed
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
            Not found
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" />
            Saved in CRM
          </span>
        </div>
      </div>
      <div ref={containerRef} className="z-0 h-[440px] w-full" aria-label="OpenStreetMap business map" />
    </div>
  );
}
