import axios, { AxiosInstance, AxiosResponse } from 'axios';
import * as crypto from 'crypto';

export interface IndicoApiOptions {
  baseUrl: string;
  bearerToken?: string;
  apiKey?: string;
  apiSecret?: string;
}

export interface EventDetails {
  id: string;
  title: string;
  description?: string;
  startDate: string;
  endDate: string;
  location?: string;
  url?: string;
  category?: string;
  contributions?: any[];
  materials?: any[];
}

export interface SearchEventParams {
  categoryId?: string;
  from?: string;
  to?: string;
  detail?: string;
  limit?: number;
  offset?: number;
}

export interface SearchEventsResult {
  events: EventDetails[];
  total: number;
  hasMore: boolean;
}

export class IndicoAPI {
  private baseUrl: string;
  private bearerToken?: string;
  private apiKey?: string;
  private apiSecret?: string;
  private client: AxiosInstance;

  constructor(options: IndicoApiOptions) {
    this.baseUrl = options.baseUrl.replace(/\/$/, '');
    this.bearerToken = options.bearerToken;
    this.apiKey = options.apiKey;
    this.apiSecret = options.apiSecret;

    this.client = axios.create({
      timeout: 30000,
      headers: {
        'Content-Type': 'application/json',
        'User-Agent': 'Indico-MCP-Server-Node/1.0',
        ...(this.bearerToken && { Authorization: `Bearer ${this.bearerToken}` })
      }
    });
  }

  private buildIndicoRequest(
    path: string, 
    params: Record<string, any> = {}, 
    onlyPublic = false, 
    persistent = false
  ): string {
    const items = Object.entries(params);
    
    if (this.apiKey) {
      items.push(['apikey', this.apiKey]);
    }
    if (onlyPublic) {
      items.push(['onlypublic', 'yes']);
    }
    
    if (this.apiSecret) {
      if (!persistent) {
        items.push(['timestamp', Math.floor(Date.now() / 1000).toString()]);
      }
      
      const query = items
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
        .join('&');
      
      const signature = crypto
        .createHmac('sha1', this.apiSecret)
        .update(`${path}?${query}`)
        .digest('hex');
      
      items.push(['signature', signature]);
    }
    
    const queryString = items
      .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
      .join('&');
    
    return `${this.baseUrl}${path}?${queryString}`;
  }

  async get(path: string, params: Record<string, any> = {}): Promise<any> {
    const url = this.buildIndicoRequest(path, params);
    const response = await this.client.get(url);
    return response.data;
  }

  async post(path: string, data: Record<string, any> = {}): Promise<any> {
    const url = `${this.baseUrl}${path}`;
    const response = await this.client.post(url, data);
    return response.data;
  }

  async getUserInfo(): Promise<any> {
    if (!this.bearerToken) {
      throw new Error('Bearer token required for user info');
    }
    return await this.get('/api/user/');
  }

  async searchEvents(params: SearchEventParams = {}): Promise<SearchEventsResult> {
    const categoryId = params.categoryId || '0';
    const searchParams: Record<string, any> = {
      detail: params.detail || 'events'
    };

    if (params.from) searchParams.from = params.from;
    if (params.to) searchParams.to = params.to;
    if (params.limit) searchParams.limit = params.limit;
    if (params.offset) searchParams.offset = params.offset;

    try {
      const data = await this.get(`/export/categ/${categoryId}.json`, searchParams);
      
      if (!data || !data.results) {
        return { events: [], total: 0, hasMore: false };
      }

      const events = Array.isArray(data.results) ? data.results : [data.results];
      const processedEvents = events
        .filter((item: any) => item && typeof item === 'object')
        .map((event: any) => this.processEventData(event));

      return {
        events: processedEvents,
        total: data.count || processedEvents.length,
        hasMore: (params.offset || 0) + processedEvents.length < (data.count || processedEvents.length)
      };
    } catch (error) {
      console.error('Error searching events:', error);
      return { events: [], total: 0, hasMore: false };
    }
  }

  async searchEventsByTerm(
    searchTerm: string,
    categoryId = '0',
    limit = 50,
    offset = 0
  ): Promise<SearchEventsResult> {
    const params = {
      detail: 'events',
      limit,
      offset
    };

    try {
      const data = await this.get(`/export/categ/${categoryId}.json`, params);
      
      if (!data || !data.results) {
        return { events: [], total: 0, hasMore: false };
      }

      const events = Array.isArray(data.results) ? data.results : [data.results];
      const filteredEvents = events
        .filter((event: any) => {
          if (!event || typeof event !== 'object') return false;
          
          const title = event.title?.toLowerCase() || '';
          const description = event.description?.toLowerCase() || '';
          const search = searchTerm.toLowerCase();
          
          return title.includes(search) || description.includes(search);
        })
        .map((event: any) => this.processEventData(event));

      return {
        events: filteredEvents,
        total: filteredEvents.length,
        hasMore: false
      };
    } catch (error) {
      console.error('Error searching events by term:', error);
      return { events: [], total: 0, hasMore: false };
    }
  }

  async getEventDetails(eventId: string): Promise<EventDetails | null> {
    try {
      const data = await this.get(`/export/event/${eventId}.json`);
      
      if (!data || !data.results) {
        return null;
      }

      return this.processEventData(data.results);
    } catch (error) {
      console.error(`Error getting event details for ${eventId}:`, error);
      return null;
    }
  }

  async getEventContributions(eventId: string): Promise<any[]> {
    try {
      const data = await this.get(`/export/event/${eventId}.json`, { detail: 'contributions' });
      
      if (!data || !data.results || !data.results.contributions) {
        return [];
      }

      return Object.values(data.results.contributions);
    } catch (error) {
      console.error(`Error getting event contributions for ${eventId}:`, error);
      return [];
    }
  }

  async searchCategories(searchTerm?: string): Promise<any[]> {
    try {
      const data = await this.get('/export/categ/0.json', { detail: 'categories' });
      
      if (!data || !data.results) {
        return [];
      }

      let categories = Object.values(data.results);
      
      if (searchTerm) {
        const search = searchTerm.toLowerCase();
        categories = categories.filter((cat: any) => 
          cat.title?.toLowerCase().includes(search) ||
          cat.description?.toLowerCase().includes(search)
        );
      }

      return categories;
    } catch (error) {
      console.error('Error searching categories:', error);
      return [];
    }
  }

  async getFiles(eventId: string): Promise<any[]> {
    try {
      const data = await this.get(`/export/event/${eventId}.json`);
      
      if (!data || !data.results || !data.results.material) {
        return [];
      }

      const files: any[] = [];
      
      for (const material of Object.values(data.results.material)) {
        if (material && typeof material === 'object' && (material as any).resources) {
          for (const resource of Object.values((material as any).resources)) {
            if (resource && typeof resource === 'object') {
              files.push(resource);
            }
          }
        }
      }

      return files;
    } catch (error) {
      console.error(`Error getting files for event ${eventId}:`, error);
      return [];
    }
  }

  private processEventData(event: any): EventDetails {
    return {
      id: event.id?.toString() || '',
      title: event.title || 'Untitled Event',
      description: event.description || undefined,
      startDate: event.startDate?.date || event.start_date || '',
      endDate: event.endDate?.date || event.end_date || '',
      location: event.location || event.venue || undefined,
      url: event.url || undefined,
      category: event.category || undefined,
      contributions: event.contributions ? Object.values(event.contributions) : undefined,
      materials: event.material ? Object.values(event.material) : undefined
    };
  }
}