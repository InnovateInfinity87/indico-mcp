#!/usr/bin/env ts-node
/**
 * Simple test to verify TypeScript search implementation
 */
import { IndicoAPI } from '../src/indicoApi';

async function testSearch() {
  // Use public Indico instance
  const baseUrl = 'https://indico.cern.ch';

  // Create API client (no auth needed for public searches)
  const api = new IndicoAPI({ baseUrl });

  // Test search
  const searchTerm = 'joint accelerator performance workshop 2024';
  console.log(`Searching for: '${searchTerm}'\n`);

  try {
    const result = await api.searchEventsByTerm(searchTerm, 10);

    console.log(`Comprehensive search results for '${searchTerm}':`);
    console.log(`Total items found across all content types: ${result.total}\n`);

    // Display results by category
    for (const [searchType, data] of Object.entries(result.results)) {
      const displayName = data.display_name;
      const results = data.results;
      const count = data.count;

      console.log(`📋 ${displayName} (${count} found):`);

      // Display first few results of each type
      const displayLimit = Math.min(5, results.length);
      for (let i = 0; i < displayLimit; i++) {
        const formatted = api.formatSearchResult(results[i], searchType, i + 1);
        console.log(formatted);
      }

      if (count > displayLimit) {
        console.log(`   ... and ${count - displayLimit} more ${displayName.toLowerCase()}\n`);
      }
      console.log('');
    }

    console.log('✅ TypeScript search completed successfully');
  } catch (error) {
    console.error('❌ Error:', error);
    if (error instanceof Error) {
      console.error(error.stack);
    }
  }
}

testSearch().catch(console.error);
