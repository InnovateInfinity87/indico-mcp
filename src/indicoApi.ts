import axios, { AxiosInstance, AxiosResponse } from 'axios';
import * as crypto from 'crypto';
import * as fs from 'fs';
import * as path from 'path';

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
  matchType?: 'title' | 'speaker';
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

export interface FileInfo {
  filename: string;
  attachment_id?: string;
  folder_id?: string;
  contrib_id?: string;
  resource_id?: string;
  material_id?: string;
  size: string | number;
  source: string;
  type: 'event_material' | 'contribution_attachment';
  download_url?: string;
  api_path?: string;
  legacy_path?: string;
}

export interface DownloadResult {
  success: boolean;
  filename?: string;
  filePath?: string;
  size?: number;
  contentType?: string;
  method?: string;
  content?: string;
  error?: string;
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

    // Create axios client with minimal default headers to avoid conflicts
    this.client = axios.create({
      timeout: 30000
      // No default headers - we'll set them per request to avoid conflicts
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
      
      // Sort items by key (case-insensitive) to match Python implementation
      const sortedItems = items.sort(([a], [b]) => a.toLowerCase().localeCompare(b.toLowerCase()));
      
      const query = sortedItems
        .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
        .join('&');
      
      const signature = crypto
        .createHmac('sha1', this.apiSecret)
        .update(`${path}?${query}`)
        .digest('hex');
      
      sortedItems.push(['signature', signature]);
      
      const queryString = sortedItems
        .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
        .join('&');
      
      return `${this.baseUrl}${path}?${queryString}`;
    }
    
    const queryString = items
      .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
      .join('&');
    
    return `${this.baseUrl}${path}${queryString ? '?' + queryString : ''}`;
  }

  async get(path: string, params: Record<string, any> = {}): Promise<any> {
    const url = this.buildIndicoRequest(path, params);
    
    // If using API key+secret authentication, don't send Bearer token headers
    const useTokenSecret = this.apiSecret && this.apiKey;
    const headers: Record<string, string> = {
      'User-Agent': 'Indico-MCP-Server/1.0'  // Match Python exactly
    };
    
    // Only add Bearer token if NOT using API key+secret
    if (this.bearerToken && !useTokenSecret) {
      headers.Authorization = `Bearer ${this.bearerToken}`;
    }
    
    const response = await this.client.get(url, { headers });
    return response.data;
  }

  async post(path: string, data: Record<string, any> = {}): Promise<any> {
    const postData = { ...data };
    const postHeaders: Record<string, string> = {
      'User-Agent': 'Indico-MCP-Server/1.0'
    };

    if (this.apiSecret && this.apiKey) {
      // For API key + secret authentication, use HMAC signature
      const items = Object.entries(postData);
      items.push(['apikey', this.apiKey]);
      items.push(['timestamp', Math.floor(Date.now() / 1000).toString()]);
      
      const sortedItems = items.sort(([a], [b]) => a.toLowerCase().localeCompare(b.toLowerCase()));
      
      // Build URL for signature
      const query = sortedItems.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
      const urlForSignature = `${path}?${query}`;
      
      const signature = crypto
        .createHmac('sha1', this.apiSecret)
        .update(urlForSignature)
        .digest('hex');

      // Add signature to post data
      postData.apikey = this.apiKey;
      postData.timestamp = sortedItems.find(([k]) => k === 'timestamp')?.[1];
      postData.signature = signature;

      const url = `${this.baseUrl}${path}`;
      const response = await this.client.post(url, postData, { headers: postHeaders });
      return response.data;
    } else if (path.includes('roomBooking') && this.apiKey) {
      // For room booking API without secret, use simple API key
      postData.ak = this.apiKey;
      const url = `${this.baseUrl}${path}`;
      const response = await this.client.post(url, postData, { headers: postHeaders });
      return response.data;
    } else if (path.startsWith('/api/') && this.bearerToken) {
      // For other API endpoints, use Bearer token with form data
      postHeaders.Authorization = `Bearer ${this.bearerToken}`;
      const url = `${this.baseUrl}${path}`;
      const response = await this.client.post(url, postData, { headers: postHeaders });
      return response.data;
    } else {
      // For JSON endpoints with Bearer token
      if (this.bearerToken) {
        postHeaders.Authorization = `Bearer ${this.bearerToken}`;
        postHeaders['Content-Type'] = 'application/json';
      }
      const url = `${this.baseUrl}${path}`;
      const response = await this.client.post(url, postData, { headers: postHeaders });
      return response.data;
    }
  }

  async getBinary(
    path: string, 
    params: Record<string, any> = {}, 
    forceTokenSecret = false
  ): Promise<AxiosResponse> {
    const useTokenSecret = forceTokenSecret || (this.apiSecret && !this.bearerToken);
    
    if (useTokenSecret && this.apiSecret && this.apiKey) {
      // Use HMAC signature authentication for API key + secret
      const url = this.buildIndicoRequest(path, params);
      return await this.client.get(url, { 
        responseType: 'arraybuffer',
        headers: {
          'User-Agent': 'Indico-MCP-Server/1.0'  // Match Python exactly
        }
      });
    } else {
      // Use Bearer token authentication or public access
      const searchParams = new URLSearchParams(params).toString();
      const url = `${this.baseUrl}${path}${searchParams ? '?' + searchParams : ''}`;
      
      const headers: Record<string, string> = {
        'User-Agent': 'Indico-MCP-Server/1.0'  // Match Python exactly
      };
      
      if (this.bearerToken) {
        headers.Authorization = `Bearer ${this.bearerToken}`;
      }
      
      try {
        return await this.client.get(url, { 
          responseType: 'arraybuffer',
          headers 
        });
      } catch (error) {
        // Enhanced error reporting
        if (error instanceof Error) {
          console.log(`Binary download failed for ${path}: ${error.message}`);
        }
        throw error;
      }
    }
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
      pretty: 'yes'
    };

    if (params.from) searchParams.from = params.from;
    if (params.to) searchParams.to = params.to;
    if (params.limit) searchParams.limit = params.limit.toString();
    if (params.offset) searchParams.offset = params.offset.toString();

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
    try {
      // Use the proper Indico event search API endpoint: /export/event/search/TERM.json
      const params: Record<string, any> = {
        pretty: 'yes'
      };
      
      if (limit) {
        params.limit = limit.toString();
      }
      if (offset) {
        params.offset = offset.toString();
      }

      const encodedTerm = encodeURIComponent(searchTerm);
      const data = await this.get(`/export/event/search/${encodedTerm}.json`, params);
      
      if (!data || !data.results) {
        return { events: [], total: 0, hasMore: false };
      }

      const events = Array.isArray(data.results) ? data.results : [data.results];
      const processedEvents = events
        .filter((event: any) => event && typeof event === 'object')
        .map((event: any) => this.processEventData(event));

      return {
        events: processedEvents,
        total: data.count || processedEvents.length,
        hasMore: false
      };
    } catch (error) {
      console.error('Error searching events by term:', error);
      // Fallback: try with stage-based search
      try {
        const titleResults = await this.searchEventTitles(searchTerm, limit, offset);
        const speakerResults = await this.searchEventSpeakers(searchTerm, categoryId, Math.min(limit, 20));
        const combinedEvents = this.combineSearchResults(titleResults.events, speakerResults.events);
        const sortedEvents = this.sortSearchResults(combinedEvents, searchTerm);
        const finalEvents = sortedEvents.slice(offset, offset + limit);
        
        return {
          events: finalEvents,
          total: combinedEvents.length,
          hasMore: offset + finalEvents.length < combinedEvents.length
        };
      } catch (fallbackError) {
        console.error('Fallback search also failed:', fallbackError);
        return { events: [], total: 0, hasMore: false };
      }
    }
  }

  private async searchEventTitles(
    searchTerm: string,
    limit = 50,
    offset = 0
  ): Promise<SearchEventsResult> {
    const params: Record<string, any> = {
      pretty: 'yes'
    };
    
    if (limit) {
      params.limit = limit.toString();
    }
    if (offset) {
      params.offset = offset.toString();
    }

    try {
      const encodedTerm = encodeURIComponent(searchTerm);
      const data = await this.get(`/export/event/search/${encodedTerm}.json`, params);
      
      if (!data || !data.results) {
        return { events: [], total: 0, hasMore: false };
      }

      const events = Array.isArray(data.results) ? data.results : [data.results];
      const processedEvents = events
        .filter((event: any) => event && typeof event === 'object')
        .map((event: any) => this.processEventData(event));

      return {
        events: processedEvents,
        total: data.count || processedEvents.length,
        hasMore: false
      };
    } catch (error) {
      console.error('Error searching event titles:', error);
      return { events: [], total: 0, hasMore: false };
    }
  }

  private async searchEventSpeakers(
    searchTerm: string,
    categoryId = '0',
    sampleSize = 20
  ): Promise<SearchEventsResult> {
    try {
      // Get recent events to search through
      const recentEvents = await this.searchEvents({ categoryId, limit: sampleSize });
      const matchingEvents: EventDetails[] = [];
      
      const search = searchTerm.toLowerCase();
      
      for (const event of recentEvents.events) {
        try {
          // Get detailed event data with contributions
          const data = await this.get(`/export/event/${event.id}.json`, { detail: 'contributions' });
          const eventData = Array.isArray(data.results) ? data.results[0] : data.results;
          
          if (!eventData || !eventData.contributions) continue;
          
          // Search through contributions and speakers
          let foundMatch = false;
          for (const contribution of Object.values(eventData.contributions)) {
            const contrib = contribution as any;
            
            // Check contribution title
            if (contrib.title?.toLowerCase().includes(search)) {
              foundMatch = true;
              break;
            }
            
            // Check speakers
            if (contrib.speakers && Array.isArray(contrib.speakers)) {
              for (const speaker of contrib.speakers) {
                const firstName = speaker.first_name?.toLowerCase() || '';
                const lastName = speaker.last_name?.toLowerCase() || '';
                const fullName = speaker.fullName?.toLowerCase() || '';
                const affiliation = speaker.affiliation?.toLowerCase() || '';
                
                if (firstName.includes(search) || 
                    lastName.includes(search) || 
                    fullName.includes(search) ||
                    affiliation.includes(search)) {
                  foundMatch = true;
                  break;
                }
              }
            }
            
            if (foundMatch) break;
          }
          
          if (foundMatch) {
            matchingEvents.push(this.processEventData(eventData));
          }
        } catch (error) {
          // Skip events that can't be fetched
          continue;
        }
      }
      
      return {
        events: matchingEvents,
        total: matchingEvents.length,
        hasMore: false
      };
    } catch (error) {
      console.error('Error searching event speakers:', error);
      return { events: [], total: 0, hasMore: false };
    }
  }

  private combineSearchResults(titleResults: EventDetails[], speakerResults: EventDetails[]): EventDetails[] {
    const eventMap = new Map<string, EventDetails>();
    
    // Add title results first (higher priority)
    for (const event of titleResults) {
      eventMap.set(event.id, { ...event, matchType: 'title' as any });
    }
    
    // Add speaker results, avoiding duplicates
    for (const event of speakerResults) {
      if (!eventMap.has(event.id)) {
        eventMap.set(event.id, { ...event, matchType: 'speaker' as any });
      }
    }
    
    return Array.from(eventMap.values());
  }

  private sortSearchResults(events: EventDetails[], searchTerm: string): EventDetails[] {
    return events.sort((a, b) => {
      // Title matches come first
      const aMatchType = (a as any).matchType || 'title';
      const bMatchType = (b as any).matchType || 'title';
      
      if (aMatchType !== bMatchType) {
        return aMatchType === 'title' ? -1 : 1;
      }
      
      // Then by date (newer first)
      return new Date(b.startDate).getTime() - new Date(a.startDate).getTime();
    });
  }

  async getEventDetails(eventId: string): Promise<EventDetails | null> {
    try {
      const data = await this.get(`/export/event/${eventId}.json`);
      
      if (!data || !data.results) {
        return null;
      }

      // Handle both array and single object responses from Indico API
      const eventData = Array.isArray(data.results) ? data.results[0] : data.results;
      
      if (!eventData) {
        return null;
      }

      return this.processEventData(eventData);
    } catch (error) {
      console.error(`Error getting event details for ${eventId}:`, error);
      return null;
    }
  }

  async getEventContributions(eventId: string): Promise<any[]> {
    try {
      const data = await this.get(`/export/event/${eventId}.json`, { detail: 'contributions' });
      
      if (!data || !data.results) {
        return [];
      }

      // Handle both array and single object responses from Indico API
      const eventData = Array.isArray(data.results) ? data.results[0] : data.results;
      
      if (!eventData || !eventData.contributions) {
        return [];
      }

      return Object.values(eventData.contributions);
    } catch (error) {
      console.error(`Error getting event contributions for ${eventId}:`, error);
      return [];
    }
  }

  async searchCategories(searchTerm?: string): Promise<any[]> {
    try {
      const data = await this.get('/export/categ/0.json');
      
      if (!data || !data.results) {
        return [];
      }

      // Handle both array and object responses from Indico API
      let categories: any[] = [];
      if (Array.isArray(data.results)) {
        categories = data.results;
      } else if (typeof data.results === 'object') {
        categories = Object.values(data.results);
      }
      
      if (searchTerm) {
        const search = searchTerm.toLowerCase();
        categories = categories.filter((cat: any) => 
          cat.title?.toLowerCase().includes(search) ||
          cat.name?.toLowerCase().includes(search) ||
          cat.description?.toLowerCase().includes(search)
        );
      }

      return categories;
    } catch (error) {
      console.error('Error searching categories:', error);
      return [];
    }
  }

  async downloadFileWithAuth(fileInfo: FileInfo, eventId: string): Promise<AxiosResponse | null> {
    const downloadMethods: Array<[string, string]> = [];

    // Method 1: Use download_url if available (this should be the primary method)
    if (fileInfo.download_url) {
      let urlPath = fileInfo.download_url;
      if (urlPath.startsWith(this.baseUrl)) {
        urlPath = urlPath.substring(this.baseUrl.length);
      }
      downloadMethods.push(['download_url', urlPath]);
      
      // Also try with /download appended if it's not already there
      if (!urlPath.endsWith('/download')) {
        downloadMethods.push(['download_url_with_suffix', urlPath + '/download']);
      }
    }

    // Method 2: Try alternative download paths based on IDs from URL
    if (fileInfo.contrib_id && fileInfo.attachment_id) {
      const altPaths = [
        `/event/${eventId}/contributions/${fileInfo.contrib_id}/attachments/${fileInfo.attachment_id}/${fileInfo.filename}`,
        `/event/${eventId}/contributions/${fileInfo.contrib_id}/attachments/${fileInfo.attachment_id}/download`,
      ];
      
      altPaths.forEach((urlPath, i) => {
        downloadMethods.push([`reconstructed_${i}`, urlPath]);
      });
    }

    // Method 3: Legacy export paths (as fallback)
    if (fileInfo.legacy_path) {
      downloadMethods.push(['legacy_export', fileInfo.legacy_path]);
    }
    if (fileInfo.api_path && fileInfo.api_path !== fileInfo.download_url) {
      downloadMethods.push(['api_path', fileInfo.api_path]);
    }

    for (const [method, urlPath] of downloadMethods) {
      if (!urlPath) continue;

      try {
        console.log(`*** Trying ${method}: ${urlPath}`);

        // Try public access first if no authentication is configured
        if (!this.apiSecret && !this.bearerToken && !this.apiKey) {
          try {
            const response = await this.client.get(`${this.baseUrl}${urlPath}`, { 
              responseType: 'arraybuffer',
              headers: {
                'User-Agent': 'Indico-MCP-Server-Node/1.0'
              }
            });
            if (response.status < 400) {
              console.log(`Success with ${method} (public): ${response.status}`);
              return response;
            }
          } catch (error) {
            console.log(`${method} (public) failed:`, error instanceof Error ? error.message : error);
          }
        }

        // Try with token+secret authentication first
        if (this.apiSecret) {
          try {
            const response = await this.getBinary(urlPath, {}, true);
            if (response.status < 400) {
              console.log(`Success with ${method} (token+secret): ${response.status}`);
              return response;
            }
          } catch (error) {
            console.log(`${method} (token+secret) failed:`, error instanceof Error ? error.message : error);
          }
        }

        // Try with bearer token authentication
        if (this.bearerToken) {
          try {
            const response = await this.getBinary(urlPath, {}, false);
            if (response.status < 400) {
              console.log(`Success with ${method} (bearer): ${response.status}`);
              return response;
            }
          } catch (error) {
            console.log(`${method} (bearer) failed:`, error instanceof Error ? error.message : error);
          }
        }

        // Try with API key if available (without secret)
        if (this.apiKey && !this.apiSecret) {
          try {
            const params = new URLSearchParams({ apikey: this.apiKey }).toString();
            const url = `${this.baseUrl}${urlPath}?${params}`;
            const response = await this.client.get(url, { 
              responseType: 'arraybuffer',
              headers: {
                'User-Agent': 'Indico-MCP-Server-Node/1.0'
              }
            });
            if (response.status < 400) {
              console.log(`Success with ${method} (apikey): ${response.status}`);
              return response;
            }
          } catch (error) {
            console.log(`${method} (apikey) failed:`, error instanceof Error ? error.message : error);
          }
        }
      } catch (error) {
        console.log(`${method} error:`, error instanceof Error ? error.message : error);
        continue;
      }
    }

    return null;
  }

  async getFiles(eventId: string, downloadFiles = false, downloadDir?: string): Promise<{files: FileInfo[], downloads?: DownloadResult[]}> {
    try {
      // Get event details with contributions
      const data = await this.get(`/export/event/${eventId}.json`, { detail: 'contributions' });
      
      if (!data || !data.results) {
        return { files: [] };
      }

      const eventData = Array.isArray(data.results) ? data.results[0] : data.results;
      if (!eventData) {
        return { files: [] };
      }

      const filesFound: FileInfo[] = [];

      // 1. Check event-level materials
      if (eventData.material) {
        for (const material of Object.values(eventData.material)) {
          const mat = material as any;
          const resources = mat.resources || {};
          
          for (const resource of Object.values(resources)) {
            const res = resource as any;
            filesFound.push({
              filename: res.name || 'unknown_file',
              resource_id: res.id?.toString(),
              material_id: mat.id?.toString(),
              size: res.size || 'unknown size',
              source: `Event Material: ${mat.title || 'Unknown'}`,
              type: 'event_material',
              api_path: `/export/event/${eventId}/material/${mat.id}/${res.id}.bin`,
              download_url: res.url
            });
          }
        }
      }

      // 2. Check contribution-level materials/attachments
      if (eventData.contributions) {
        for (const contribution of Object.values(eventData.contributions)) {
          const contrib = contribution as any;
          const folders = contrib.folders || [];

          for (const folder of folders) {
            const attachments = folder.attachments || [];
            
            for (const attachment of attachments) {
              const filename = attachment.filename || attachment.title || 'unknown_file';
              
              // Extract the real contribution ID and attachment ID from the download_url if available
              let realContribId = contrib.id?.toString();
              let realAttachmentId = attachment.id?.toString();
              const downloadUrl = attachment.download_url || attachment.url;
              if (downloadUrl) {
                const contribMatch = downloadUrl.match(/\/contributions\/(\d+)\//);
                if (contribMatch) {
                  realContribId = contribMatch[1];
                }
                const attachMatch = downloadUrl.match(/\/attachments\/\d+\/(\d+)\//);
                if (attachMatch) {
                  realAttachmentId = attachMatch[1];
                }
              }
              
              filesFound.push({
                filename,
                attachment_id: realAttachmentId,
                folder_id: folder.id?.toString(),
                contrib_id: realContribId,
                size: attachment.size || 'unknown size',
                source: `Contribution: ${contrib.title || 'Unknown'} / Folder: ${folder.title || 'None'}`,
                type: 'contribution_attachment',
                download_url: downloadUrl,
                api_path: downloadUrl ? downloadUrl.replace(/^https?:\/\/[^\/]+/, '') : `/event/${eventId}/contributions/${realContribId}/attachments/${realAttachmentId}/${filename}`,
                legacy_path: `/export/event/${eventId}/contrib/${realContribId}/material/${folder.id}/${realAttachmentId}.bin`
              });
            }
          }
        }
      }

      if (!downloadFiles) {
        return { files: filesFound };
      }

      // Download files if requested
      // Note: We'll try downloads even without authentication as some files may be public

      const downloads: DownloadResult[] = [];
      const saveDir = downloadDir || `downloads/${eventId}`;
      
      // Create download directory
      if (!fs.existsSync(saveDir)) {
        fs.mkdirSync(saveDir, { recursive: true });
      }

      const maxDownloads = Math.min(filesFound.length, 10); // Limit downloads
      
      for (let i = 0; i < maxDownloads; i++) {
        const fileInfo = filesFound[i];
        
        try {
          const fileResponse = await this.downloadFileWithAuth(fileInfo, eventId);
          
          if (!fileResponse) {
            downloads.push({
              success: false,
              filename: fileInfo.filename,
              error: 'All download methods failed'
            });
            continue;
          }

          // Get file metadata
          const contentType = fileResponse.headers['content-type'] || 'application/octet-stream';
          const contentLength = fileResponse.headers['content-length'] || fileResponse.data.length;

          // Sanitize filename
          const safeFilename = fileInfo.filename.replace(/[^a-zA-Z0-9.\-_\s]/g, '').trim() || 'downloaded_file';
          let filePath = path.join(saveDir, safeFilename);

          // Handle duplicate filenames
          let counter = 1;
          const originalPath = filePath;
          while (fs.existsSync(filePath)) {
            const ext = path.extname(originalPath);
            const base = path.basename(originalPath, ext);
            filePath = path.join(saveDir, `${base}_${counter}${ext}`);
            counter++;
          }

          // Write file
          fs.writeFileSync(filePath, fileResponse.data);

          // Extract content for text files
          let content: string | undefined;
          if (contentType.startsWith('text/') || safeFilename.endsWith('.txt')) {
            content = fileResponse.data.toString('utf-8');
          } else if (contentType === 'application/pdf') {
            content = `[PDF file - ${contentLength} bytes. Use a PDF reader to view content.]`;
          } else {
            content = `[Binary file - ${contentType}, ${contentLength} bytes]`;
          }

          downloads.push({
            success: true,
            filename: fileInfo.filename,
            filePath,
            size: parseInt(contentLength.toString()) || 0,
            contentType,
            content
          });

        } catch (error) {
          downloads.push({
            success: false,
            filename: fileInfo.filename,
            error: error instanceof Error ? error.message : String(error)
          });
        }
      }

      return { files: filesFound, downloads };
      
    } catch (error) {
      console.error(`Error getting files for event ${eventId}:`, error);
      return { files: [] };
    }
  }

  async downloadSingleAttachment(downloadUrl: string, filename?: string): Promise<DownloadResult> {
    try {
      // Extract path from URL if it's a full URL
      let urlPath = downloadUrl;
      if (urlPath.startsWith(this.baseUrl)) {
        urlPath = urlPath.substring(this.baseUrl.length);
      } else if (urlPath.startsWith('http')) {
        return {
          success: false,
          error: `Cannot download external URL: ${downloadUrl}. Only URLs from the configured Indico instance can be downloaded.`
        };
      }

      // Use our download method
      const fakeFileInfo: FileInfo = {
        filename: filename || 'downloaded_file',
        size: 'unknown',
        source: 'Direct download',
        type: 'contribution_attachment',
        download_url: downloadUrl,
        api_path: urlPath,
        legacy_path: urlPath
      };

      const fileResponse = await this.downloadFileWithAuth(fakeFileInfo, 'unknown');

      if (!fileResponse) {
        return {
          success: false,
          error: `Failed to download file from ${downloadUrl}. All download methods failed.`
        };
      }

      // Get file metadata
      const contentType = fileResponse.headers['content-type'] || 'application/octet-stream';
      const contentLength = fileResponse.headers['content-length'] || fileResponse.data.length;

      // Generate filename if not provided
      if (!filename) {
        const urlParts = downloadUrl.split('/');
        filename = urlParts[urlParts.length - 1] || 'downloaded_file';
        filename = filename.replace(/[^a-zA-Z0-9.\-_\s]/g, '').trim() || 'downloaded_file';
      }

      // Save file
      const saveDir = 'downloads/single_attachments';
      if (!fs.existsSync(saveDir)) {
        fs.mkdirSync(saveDir, { recursive: true });
      }

      const safeFilename = filename.replace(/[^a-zA-Z0-9.\-_\s]/g, '').trim() || 'downloaded_file';
      let filePath = path.join(saveDir, safeFilename);

      // Handle duplicates
      let counter = 1;
      const originalPath = filePath;
      while (fs.existsSync(filePath)) {
        const ext = path.extname(originalPath);
        const base = path.basename(originalPath, ext);
        filePath = path.join(saveDir, `${base}_${counter}${ext}`);
        counter++;
      }

      fs.writeFileSync(filePath, fileResponse.data);

      // Extract content preview
      let content: string | undefined;
      if (contentType.startsWith('text/')) {
        content = fileResponse.data.toString('utf-8').substring(0, 1000);
        if (fileResponse.data.length > 1000) content += '...';
      } else if (contentType === 'application/pdf') {
        content = `[PDF file - ${contentLength} bytes. Use a PDF reader to view content.]`;
      } else {
        content = `[Binary file - ${contentType}, ${contentLength} bytes]`;
      }

      return {
        success: true,
        filename,
        filePath,
        size: parseInt(contentLength.toString()) || 0,
        contentType,
        content
      };

    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : String(error)
      };
    }
  }

  private processEventData(event: any): EventDetails {
    // Handle startDate and endDate objects
    const startDate = event.startDate ? 
      (typeof event.startDate === 'object' ? 
        `${event.startDate.date} ${event.startDate.time || ''}`.trim() : 
        event.startDate) : 
      (event.start_date || '');
      
    const endDate = event.endDate ? 
      (typeof event.endDate === 'object' ? 
        `${event.endDate.date} ${event.endDate.time || ''}`.trim() : 
        event.endDate) : 
      (event.end_date || '');

    return {
      id: event.id?.toString() || '',
      title: event.title || 'Untitled Event',
      description: event.description || undefined,
      startDate,
      endDate,
      location: event.location || event.venue || undefined,
      url: event.url || undefined,
      category: event.category || undefined,
      contributions: event.contributions ? Object.values(event.contributions) : undefined,
      materials: event.material ? Object.values(event.material) : undefined
    };
  }
}